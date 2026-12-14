#!/usr/bin/env bash
set -euo pipefail

PROMPT="${1:-hello}"
TARGET_URL="${LLM_URL:-http://127.0.0.1:8080}"
DEPLOYMENT="llm"
SERVICE="llm"
SCALEDOBJECT="llm-autoscaler"
NAMESPACE="default"
LOCAL_PORT="${LOCAL_PORT:-8080}"

for cmd in kubectl curl python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: '$cmd' is required." >&2
    exit 1
  fi
done

PF_PID=""
PAUSED="0"

cleanup() {
  if [ -n "$PF_PID" ] && kill -0 "$PF_PID" 2>/dev/null; then
    kill "$PF_PID" 2>/dev/null || true
    wait "$PF_PID" 2>/dev/null || true
  fi
  if [ "$PAUSED" = "1" ]; then
    echo "==> Resuming KEDA autoscaling on scaledobject/${SCALEDOBJECT}"
    kubectl annotate scaledobject "$SCALEDOBJECT" -n "$NAMESPACE" \
      autoscaling.keda.sh/paused-replicas- >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

now_ms() {
  python3 -c 'import time; print(int(time.time() * 1000))'
}

START_MS="$(now_ms)"
READY="$(kubectl get deploy "$DEPLOYMENT" -n "$NAMESPACE" -o jsonpath='{.status.readyReplicas}' 2>/dev/null || true)"
READY="${READY:-0}"

if [ "$READY" -eq 0 ]; then
  echo "==> deploy/${DEPLOYMENT} is at 0/0 replicas (scaled to zero)."
  echo "==> Note: a bare Prometheus scaler cannot wake from 0 because /metrics disappears with the pod."
  echo "==> In production, put the KEDA HTTP Add-on (or a queue/gateway metric) in front of the Service."
  echo "==> Waking deploy/${DEPLOYMENT} via autoscaling.keda.sh/paused-replicas=1 on scaledobject/${SCALEDOBJECT}..."
  kubectl annotate scaledobject "$SCALEDOBJECT" -n "$NAMESPACE" \
    autoscaling.keda.sh/paused-replicas=1 --overwrite >/dev/null
  PAUSED="1"
  kubectl wait --for=jsonpath='{.spec.replicas}'=1 "deploy/${DEPLOYMENT}" -n "$NAMESPACE" --timeout=60s
  kubectl rollout status "deploy/${DEPLOYMENT}" -n "$NAMESPACE" --timeout=180s
fi

READY_MS="$(now_ms)"

if ! curl -sf "${TARGET_URL}/health" >/dev/null 2>&1; then
  echo "==> Starting temporary port-forward on 127.0.0.1:${LOCAL_PORT}"
  kubectl port-forward --address 127.0.0.1 "svc/${SERVICE}" "${LOCAL_PORT}:8080" \
    -n "$NAMESPACE" >/dev/null 2>&1 &
  PF_PID="$!"
  for _ in $(seq 1 30); do
    if curl -sf "${TARGET_URL}/health" >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi

if ! curl -sf "${TARGET_URL}/health" >/dev/null 2>&1; then
  echo "ERROR: Cannot reach ${TARGET_URL}/health." >&2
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

echo "==> Sending prompt: ${PROMPT}"
echo -n "==> Answer: "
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

END_MS="$(now_ms)"
WAKE_SEC="$(python3 -c "print(f'{($READY_MS - $START_MS) / 1000:.2f}')")"
TOTAL_SEC="$(python3 -c "print(f'{($END_MS - $START_MS) / 1000:.2f}')")"

echo "==> Pod wake time: ${WAKE_SEC}s"
echo "==> Total time to first answer: ${TOTAL_SEC}s"
