#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

OLLAMA_URL="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"

if ! curl -fsS "${OLLAMA_URL}/api/version" >/dev/null; then
  echo "Ollama is not reachable at ${OLLAMA_URL}. Start Ollama first." >&2
  exit 1
fi

if ! command -v promptfoo >/dev/null 2>&1; then
  echo "promptfoo is not installed. Run 01-lab-setup/setup.sh first." >&2
  exit 1
fi

rm -f results-baseline.json results-cached.json results-routed.json

echo "== [1/3] Running baseline (qwen2.5:1.5b, verbose prompt, top-k 2, no cache)..."
promptfoo eval --no-cache -j 1 -c baseline.yaml -o results-baseline.json || true

echo "== [2/3] Running cached + trimmed (response cache + concise prompt + num_predict 100)..."
rm -rf .cache
promptfoo eval --no-cache -j 1 -c cached.yaml -o results-cached.json || true

echo "== [3/3] Running routed + cached (adds llama3.2:1b for easy queries)..."
rm -rf .cache
promptfoo eval --no-cache -j 1 -c routed.yaml -o results-routed.json || true

python3 summarize.py
