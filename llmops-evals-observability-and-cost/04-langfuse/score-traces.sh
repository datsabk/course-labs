#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="python3"
fi

if [[ ! -f ".env" ]]; then
  cp .env.example .env
  echo "Copied .env.example to .env"
fi

TRACE_COUNT="$("$PYTHON_BIN" score_traces.py --count-only)"
if [[ "$TRACE_COUNT" == "0" ]]; then
  echo "==> No recent runbook-ask traces found; generating sample traffic first..."
  bash ./traffic.sh
fi

echo "==> Running online evals against recent Langfuse traces..."
"$PYTHON_BIN" score_traces.py --export-failures failed_traces.jsonl "$@"

echo ""
echo "Open http://127.0.0.1:3000 -> Runbook Bot Lab -> Traces (or Evaluation -> Scores) to inspect attached scores."
