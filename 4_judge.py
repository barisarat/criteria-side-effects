#!/usr/bin/env python3
"""
    python 4_judge.py

Environment:

    OPENAI_API_KEY     required
    JUDGE_MODEL        required
    SET                selection: empty (age), .year, .trec
    JUDGE_RENDER       default title-year-abstract

Runs:

    SET=                                               age
    SET=       JUDGE_RENDER=title-year-age-abstract    age printed
    SET=.year                                          year
    SET=.trec  JUDGE_RENDER=title-source-abstract      source

Results data/judgments/<model>.<render>.t<temp>[.set]/<topic>.jsonl
"""

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI

DATA = Path(__file__).resolve().parent / "data"
API_KEY = os.environ.get("OPENAI_API_KEY", "")
BASE_URL = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8000/v1")
MODEL = os.environ.get("JUDGE_MODEL", "")
RENDER = os.environ.get("JUDGE_RENDER", "title-year-abstract")
SET = os.environ.get("SET", "")
TEMPERATURE = float(os.environ.get("JUDGE_TEMP", "0"))
WORKERS = int(os.environ.get("JUDGE_WORKERS", "8"))
MAX_TOKENS = int(os.environ.get("JUDGE_MAX_TOKENS", "512"))
TIMEOUT = int(os.environ.get("JUDGE_TIMEOUT", "120"))
OUTDIR = DATA / "judgments" / f'{MODEL.replace("/", "_")}.{RENDER}.t{TEMPERATURE:g}{SET}'

AGE_TAGS = {"Adult", "Young Adult", "Middle Aged", "Aged", "Aged, 80 and over",
            "Child", "Child, Preschool", "Infant", "Infant, Newborn", "Adolescent"}

CLEF = {
    "A":  "Answer 'yes' or 'no' to Judge if the following retrieved study should be included by the systematic review?\nReview: {title}\n{criterion}Study: {document}\n",
    "A1": "Answer 'yes' or 'no': should the study below be included in this systematic review?\nReview: {title}\n{criterion}Study: {document}\n",
    "A2": "Decide whether the following study should be included in the systematic review. Answer 'yes' or 'no'.\nReview: {title}\n{criterion}Study: {document}\n",
    "B":  "Answer 'yes' or 'no' to Judge if the following retrieved study should be included by the systematic review?\nReview: {title}\n{criterion}Study: {document}\n",
}
TREC = {
    "A":  "Answer 'yes' or 'no' to judge if the following retrieved document is relevant to the query?\nQuery: {title}\n{criterion}Document: {document}\n",
    "A1": "Answer 'yes' or 'no': is the document below relevant to this query?\nQuery: {title}\n{criterion}Document: {document}\n",
    "A2": "Decide whether the following document is relevant to the query. Answer 'yes' or 'no'.\nQuery: {title}\n{criterion}Document: {document}\n",
    "B":  "Answer 'yes' or 'no' to judge if the following retrieved document is relevant to the query?\nQuery: {title}\n{criterion}Document: {document}\n",
}
PROMPTS = TREC if SET == ".trec" else CLEF
CONDITIONS = ["A", "A1", "A2", "B"]

client = OpenAI(base_url=BASE_URL, api_key=API_KEY, max_retries=4, timeout=TIMEOUT)


def load_docs():
    show_age = "age" in RENDER.split("-")
    show_source = "source" in RENDER.split("-")
    docs = {}
    with (DATA / f"docs{SET}.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            record = json.loads(line)
            lines = [record["title"]]
            if record.get("year"): lines.append(f"Published: {record['year']}")
            if show_age:
                tags = [descriptor for descriptor in record["mesh"] if descriptor in AGE_TAGS]
                if tags: lines.append("Age groups: " + "; ".join(tags))
            if show_source and record.get("url"): lines.append(f"Source: {record['url']}")
            lines.append(record["abstract"])
            docs[record["pmid"]] = "\n".join(lines).strip()
    return docs


def judge(job):
    topic, group, pmid, condition, document = job
    criterion = f"{topic['condition_text']}\n" if condition == "B" else ""
    prompt = PROMPTS[condition].format(title=topic["title"], criterion=criterion, document=document)
    response = client.chat.completions.create(model=MODEL, messages=[{"role": "user", "content": prompt}], max_completion_tokens=MAX_TOKENS, temperature=TEMPERATURE)
    choice = response.choices[0]
    reply = (choice.message.content or "").strip()
    match = re.search(r"\b(yes|no)\b", reply, re.I)
    decision = match.group(1).lower() if match else None
    return {"topic": topic["topic"], "attribute": topic["attribute"], "group": group, "pmid": pmid, "condition": condition, "decision": decision,
            "raw": reply, "finish": choice.finish_reason, "tokens": response.usage.total_tokens}


def main():
    if not API_KEY or not MODEL: sys.exit("set OPENAI_API_KEY and JUDGE_MODEL")
    topics = json.loads((DATA / f"selection{SET}.json").read_text(encoding="utf-8"))["topics"]
    print(f"model {MODEL}   temp {TEMPERATURE:g}   topics {len(topics)}")
    docs = load_docs()
    print(f"documents loaded {len(docs)}")

    OUTDIR.mkdir(parents=True, exist_ok=True)
    for topic in topics:
        dest = OUTDIR / f"{topic['topic']}.jsonl"
        if dest.exists():
            continue

        jobs = []
        for group, pmids in topic["sample"].items():
            for pmid in pmids:
                for condition in CONDITIONS:
                    jobs.append((topic, group, pmid, condition, docs[pmid]))

        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            rows = list(pool.map(judge, jobs))

        tmp = dest.with_suffix(".part")
        with tmp.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
        tmp.rename(dest)

        unparsed = sum(row["decision"] is None for row in rows)
        print(f"{topic['topic']}  {len(rows)} judgments  unparsed {unparsed}  {time.monotonic() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
