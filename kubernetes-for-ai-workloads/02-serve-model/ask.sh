#!/usr/bin/env bash
set -euo pipefail

PROMPT="${1:-What is Kubernetes?}"
TARGET_URL="${LLM_URL:-http://127.0.0.1:8080}"

if ! command -v curl >/dev/null 2>&1; then
  echo "ERROR: 'curl' is required." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: 'python3' is required to format the streamed response." >&2
  exit 1
fi

PAYLOAD="$(python3 -c '
import json, sys
print(json.dumps({
    "model": "qwen2.5-0.5b-instruct",
    "stream": True,
    "max_tokens": 128,
    "messages": [{"role": "user", "content": sys.argv[1]}],
}))
' "$PROMPT")"

if ! curl -sf "${TARGET_URL}/health" >/dev/null; then
  echo "ERROR: Cannot reach ${TARGET_URL}/health." >&2
  echo "Make sure the port-forward is running in another terminal:" >&2
  echo "  kubectl port-forward --address 127.0.0.1 svc/llm-server 8080:8080" >&2
  exit 1
fi

curl -sN "${TARGET_URL}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD" | python3 -u -c '
import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line.startswith("data: "):
        continue
    data = line[6:]
    if data == "[DONE]":
        print()
        break
    chunk = json.loads(data)
    delta = chunk["choices"][0].get("delta", {})
    content = delta.get("content")
    if content:
        sys.stdout.write(content)
        sys.stdout.flush()
'
