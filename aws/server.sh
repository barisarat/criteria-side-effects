#!/usr/bin/env bash
# single vLLM server, one judge run at a time
#
#   ./server.sh token   host   install HF_TOKEN
#   ./server.sh setup   host   install uv, start vLLM for MODEL
#   ./server.sh status  host   server answers or not
#   ./server.sh ship    host   copy 4_judge.py, selection and docs for SET
#   ./server.sh seed    host   copy existing judgments, the run skips them
#   ./server.sh run     host   start the judge for MODEL, SET, JUDGE_RENDER
#   ./server.sh watch   host   topic files written, last log lines
#   ./server.sh collect host   copy judgments back to data/judgments
#   ./server.sh kill    host   stop the judge and the server
#
set -uo pipefail

KEY="${KEY:-$HOME/.ssh/v3-gpu-us-east-1.pem}"
SSH="ssh -i $KEY -o StrictHostKeyChecking=no -o ConnectTimeout=15"
MODEL="${MODEL:-Qwen/Qwen3-4B-Instruct-2507}"
MAXLEN="${MAXLEN:-16384}"
WORKERS="${WORKERS:-128}"
MAXTOK="${MAXTOK:-512}"
SET_SET="${SET+x}"
RENDER_SET="${JUDGE_RENDER+x}"
SET="${SET:-}"
RENDER="${JUDGE_RENDER:-}"
TIMEOUT="${JUDGE_TIMEOUT:-120}"
EXTRA="${EXTRA:-}"
REMOTE="/home/ubuntu/ecir"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$ROOT/data"

CMD="${1:-}"
HOST="${2:-}"
[ -n "$CMD" ] && [ -n "$HOST" ] || { sed -n '2,13p' "$0"; exit 1; }
remote() { $SSH "ubuntu@$HOST" "$1"; }

case "$CMD" in

token)
  [ -n "${HF_TOKEN:-}" ] || {
    echo "set HF_TOKEN in your environment first, for example:"
    echo "  read -rs HF_TOKEN && export HF_TOKEN"
    exit 1; }
  printf '%s' "$HF_TOKEN" | $SSH "ubuntu@$HOST" \
    "umask 077; mkdir -p ~/.cache/huggingface; cat > ~/.cache/huggingface/token; echo token installed"
  ;;

setup)
  remote "pkill -f 'vllm ser[v]e'; echo stopped"
  remote "curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; \
          setsid nohup ~/.local/bin/uv run --with vllm vllm serve $MODEL \
            --port 8000 --max-model-len $MAXLEN $EXTRA > vllm.log 2>&1 < /dev/null & \
          sleep 1; echo starting $MODEL"
  echo "the server is downloading and compiling. poll with:  $0 status $HOST"
  ;;

status)
  remote "curl -sf -m 3 -o /tmp/models.json localhost:8000/v1/models && head -c 120 /tmp/models.json || echo NOT-READY"
  ;;

ship)
  [ -f "$DATA/docs$SET.jsonl" ] || { echo "no $DATA/docs$SET.jsonl, run 3_sample.ipynb for this set"; exit 1; }
  remote "mkdir -p $REMOTE/data"
  rsync -az -e "$SSH" "$ROOT/4_judge.py" "ubuntu@$HOST:$REMOTE/"
  rsync -az --info=progress2 -e "$SSH" "$DATA/docs$SET.jsonl" "$DATA/selection$SET.json" "ubuntu@$HOST:$REMOTE/data/"
  echo "shipped set '${SET:-main}'"
  ;;

seed)
  rsync -az -e "$SSH" "$DATA/judgments/" "ubuntu@$HOST:$REMOTE/data/judgments/" && echo seeded
  ;;

run)
  [ -n "$SET_SET" ] && [ -n "$RENDER_SET" ] || {
    echo "SET and JUDGE_RENDER must both be set, empty is allowed but must be explicit:"
    echo "  SET= JUDGE_RENDER= $0 run $HOST"
    echo "  SET=.trec JUDGE_RENDER=title-source-abstract $0 run $HOST"
    exit 1; }
  n=$(remote "pgrep -cf 4_jud[g]e.py" 2>/dev/null | tr -cd "0-9")
  [ -z "$n" ] || [ "$n" = "0" ] || { echo "a judge is still running on $HOST, stop it first:  $0 kill $HOST"; exit 1; }
  echo "model $MODEL   set '${SET:-main}'   render '${RENDER:-default}'   workers $WORKERS"
  remote "cd $REMOTE && OPENAI_BASE_URL=http://127.0.0.1:8000/v1 OPENAI_API_KEY=local \
          JUDGE_MODEL=$MODEL SET='$SET' JUDGE_RENDER='${RENDER:-title-year-abstract}' \
          JUDGE_WORKERS=$WORKERS JUDGE_MAX_TOKENS=$MAXTOK JUDGE_TIMEOUT=$TIMEOUT \
          setsid nohup ~/.local/bin/uv run --with openai python 4_judge.py > $REMOTE/run.log 2>&1 < /dev/null & \
          sleep 1; echo started"
  echo "watch with:  $0 watch $HOST"
  ;;

watch)
  remote "ls $REMOTE/data/judgments/*/ 2>/dev/null | grep -c jsonl || echo 0; tail -n 3 $REMOTE/run.log 2>/dev/null"
  ;;

collect)
  mkdir -p "$DATA/judgments"
  rsync -az -e "$SSH" "ubuntu@$HOST:$REMOTE/data/judgments/" "$DATA/judgments/" && echo collected
  find "$DATA/judgments" -name '*.jsonl' | wc -l | xargs echo "topic files now local:"
  ;;

kill)
  remote "pkill -f '4_jud[g]e.py'; pkill -f 'vllm ser[v]e'; echo stopped"
  ;;

*)
  sed -n '2,13p' "$0"; exit 1
  ;;
esac
