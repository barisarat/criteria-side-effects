# Side Effects of Criteria in LLM Relevance Prompts

Code, data and LLM judgments for the ECIR 2027 short paper. 

Authors: Baris Arat, Emre Sefer

Citation will be added once the proceedings are published. 

## Contents

```text
0_trec.ipynb       -> data/selection.trec.json, data/docs.trec.jsonl
1_clef.ipynb       -> data/topics.json
2_pubmed.ipynb     -> data/pubmed/, data/records.jsonl
3_sample.ipynb     -> data/selection{,.year}.json, data/docs{,.year}.jsonl
4_judge.py         -> data/judgments/<model>.<render>.t<temp>[.set]/<topic>.jsonl
aws/server.sh      remote vLLM host for 4_judge.py
6_tables.ipynb     tables
7_agreement.ipynb  agreement
8_checks.ipynb     added line control, ground-truth inclusion
```

## Setup

```sh
uv sync
git clone --depth 1 https://github.com/CLEF-TAR/tar.git clef-tar
```

`data/trec/msmarco-docs.tsv.gz`: download URL in `0_trec.ipynb`.

## Judge

```sh
OPENAI_API_KEY=local JUDGE_MODEL=<model> SET=<set> JUDGE_RENDER=<render> uv run python 4_judge.py
```

Runs are listed in the `4_judge.py` docstring.

`data/docs*.jsonl` are not included in the repo. `0_trec.ipynb`, `2_pubmed.ipynb` and `3_sample.ipynb` rebuild the files. PubMed records fetched are subject to revision over time, so a rebuild can differ slightly. The point-in-time data used in the paper are available from the authors upon request for research purposes.
