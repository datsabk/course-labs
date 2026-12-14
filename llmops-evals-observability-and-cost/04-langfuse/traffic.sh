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

echo "==> Registering illustrative local model prices in Langfuse..."
"$PYTHON_BIN" set_prices.py

echo "==> Sending 6 tagged requests across 3 features, 3 users, and 2 environments..."

echo "[1/6] feature=triage user=alice env=prod model=llama3.2:1b"
"$PYTHON_BIN" app.py --feature triage --user alice --env prod --model llama3.2:1b --top-k 1 \
  --ask "How do I restart the payments service?"

echo "[2/6] feature=triage user=bob env=prod model=llama3.2:1b"
"$PYTHON_BIN" app.py --feature triage --user bob --env prod --model llama3.2:1b --top-k 1 \
  --ask "What causes redis OOM errors?"

echo "[3/6] feature=summary user=bob env=prod model=llama3.2:1b"
"$PYTHON_BIN" app.py --feature summary --user bob --env prod --model llama3.2:1b --top-k 2 \
  --ask "Summarise the nginx 503 and postgres disk checks."

echo "[4/6] feature=summary user=carol env=staging model=llama3.2:1b"
"$PYTHON_BIN" app.py --feature summary --user carol --env staging --model llama3.2:1b --top-k 2 \
  --ask "Summarise how to drain payment-worker and clear postgres disk."

echo "[5/6] feature=postmortem user=alice env=prod model=qwen2.5:1.5b"
"$PYTHON_BIN" app.py --feature postmortem --user alice --env prod --model qwen2.5:1.5b --top-k 3 \
  --ask "Draft a brief postmortem outline covering nginx 503 spikes, redis OOM, and payment-worker drain steps."

echo "[6/6] feature=postmortem user=alice env=prod model=qwen2.5:1.5b"
"$PYTHON_BIN" app.py --feature postmortem --user alice --env prod --model qwen2.5:1.5b --top-k 3 \
  --ask "Draft an incident review comparing postgres disk pressure and nginx 503 recovery."

echo ""
echo "Done. Open http://127.0.0.1:3000 -> Runbook Bot Lab -> Dashboards (or Traces / Users) to inspect cost by feature and user."
