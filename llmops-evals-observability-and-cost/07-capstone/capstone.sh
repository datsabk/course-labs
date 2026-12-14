#!/usr/bin/env bash
# End-to-end LLMOps capstone pipeline: local evals -> act CI gate -> Langfuse tracing -> online evals -> dataset update -> scorecard.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

OLLAMA_URL="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
LANGFUSE_URL="${LANGFUSE_BASE_URL:-http://127.0.0.1:3000}"

for cmd in docker act ollama promptfoo curl python3; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "Missing required tool: $cmd (see ../README.md)" >&2
    exit 1
  }
done

docker info >/dev/null 2>&1 || {
  echo "Docker daemon is not running. Start Docker first." >&2
  exit 1
}

curl -fsS "${OLLAMA_URL}/api/version" >/dev/null || {
  echo "Ollama is not reachable at ${OLLAMA_URL}. Start Ollama first." >&2
  exit 1
}

models_out="$(ollama list)"
for m in llama3.2:1b qwen2.5:1.5b; do
  printf '%s\n' "$models_out" | grep -q "$m" || {
    echo "Missing model $m. Run: ollama pull $m" >&2
    exit 1
  }
done

curl -fsS "${LANGFUSE_URL}/api/public/health?failIfDatabaseUnavailable=true" >/dev/null || {
  echo "Langfuse is not healthy at ${LANGFUSE_URL}. Start 01-lab-setup with 'docker compose up -d'." >&2
  exit 1
}

if [[ ! -f ".env" ]]; then
  cp .env.example .env
  echo "Copied .env.example to .env"
fi

if [[ ! -x ".venv/bin/python" ]]; then
  echo "==> Creating Python virtual environment and installing langfuse==4.0.0..."
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
PYTHON_BIN=".venv/bin/python"

# Reset mutable files so repeat runs walk cleanly from v1 -> v2 -> updated dataset
cp prompts/v1.txt prompts/system.txt
cp tests.base.yaml tests.yaml
rm -f results-v1.json results-v2.json results-ci.json failed_traces.jsonl trace_ids.json

echo "==> [1/6] Measure baseline v1 prompt locally with promptfoo..."
set +e
OLLAMA_BASE_URL="$OLLAMA_URL" promptfoo eval --no-cache -j 1 -c baseline.yaml -o results-v1.json
rc_v1=$?
set -e
if [[ "$rc_v1" -ne 0 && "$rc_v1" -ne 100 ]]; then
  echo "Baseline promptfoo eval crashed with exit code $rc_v1" >&2
  exit "$rc_v1"
fi

echo "==> [2/6] Switch prompts/system.txt to v2 and run local eval suite..."
cp prompts/v2.txt prompts/system.txt
set +e
OLLAMA_BASE_URL="$OLLAMA_URL" promptfoo eval --no-cache -j 1 -c promptfooconfig.yaml -o results-v2.json
rc_v2=$?
set -e
if [[ "$rc_v2" -ne 0 && "$rc_v2" -ne 100 ]]; then
  echo "Candidate promptfoo eval crashed with exit code $rc_v2" >&2
  exit "$rc_v2"
fi

echo "==> [3/6] Run GitHub Actions CI quality gate locally with act..."
act_args=(pull_request)
if [[ "$(uname -s)" == "Linux" ]]; then
  act_args+=(--env "OLLAMA_BASE_URL=${ACT_OLLAMA_URL:-http://127.0.0.1:11434}")
fi
act "${act_args[@]}"

echo "==> [4/6] Release v2 and record tagged production traces in Langfuse..."
"$PYTHON_BIN" trace_app.py --version v2 --env prod

echo "==> [5/6] Run online evals on Langfuse traces and grow tests.yaml..."
"$PYTHON_BIN" score_and_grow.py --limit 4 --export-failures failed_traces.jsonl

echo "==> [6/6] Generate final before-and-after scorecard..."
"$PYTHON_BIN" report.py
