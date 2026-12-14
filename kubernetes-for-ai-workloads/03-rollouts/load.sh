#!/usr/bin/env bash
set -uo pipefail

MODE="local"
if [ "${1:-}" = "--in-cluster" ]; then
  MODE="in-cluster"
elif [ -n "${1:-}" ]; then
  echo "Usage: $0 [--in-cluster]" >&2
  exit 1
fi

INTERVAL_SECONDS="${INTERVAL_SECONDS:-1}"
PAYLOAD='{"model":"qwen2.5-0.5b-instruct","max_tokens":16,"messages":[{"role":"user","content":"Say ok"}]}'
LOAD_POD="llm-load"
CURL_IMAGE="curlimages/curl:8.11.1"

if [ "$MODE" = "in-cluster" ]; then
  TARGET_URL="${LLM_URL:-http://llm:8080}"
  if ! command -v kubectl >/dev/null 2>&1; then
    echo "ERROR: 'kubectl' is required for --in-cluster mode." >&2
    exit 1
  fi
else
  TARGET_URL="${LLM_URL:-http://127.0.0.1:8080}"
  if ! command -v curl >/dev/null 2>&1; then
    echo "ERROR: 'curl' is required." >&2
    exit 1
  fi
fi

total=0
failed=0

summary() {
  if [ "$MODE" = "in-cluster" ]; then
    kubectl delete pod "$LOAD_POD" --ignore-not-found --wait=false >/dev/null 2>&1 || true
  fi
  echo ""
  echo "Load summary: ${total} requests, ${failed} failed"
  exit 0
}

trap summary INT TERM

if [ "$MODE" = "in-cluster" ]; then
  kubectl delete pod "$LOAD_POD" --ignore-not-found --wait=true >/dev/null 2>&1 || true
  kubectl run "$LOAD_POD" --restart=Never --image="$CURL_IMAGE" \
    --command -- sleep 3600 >/dev/null
  kubectl wait --for=condition=Ready "pod/${LOAD_POD}" --timeout=60s >/dev/null
  echo "Sending in-cluster requests to ${TARGET_URL}/v1/chat/completions via pod/${LOAD_POD} every ${INTERVAL_SECONDS}s (Ctrl+C or kill to stop)"
else
  echo "Sending requests to ${TARGET_URL}/v1/chat/completions every ${INTERVAL_SECONDS}s (Ctrl+C or kill to stop)"
fi

while true; do
  total=$((total + 1))
  if [ "$MODE" = "in-cluster" ]; then
    code="$(kubectl exec "$LOAD_POD" -- curl -s -o /dev/null -w "%{http_code}" --max-time 20 \
      -X POST "${TARGET_URL}/v1/chat/completions" \
      -H "Content-Type: application/json" \
      -d "$PAYLOAD" 2>/dev/null || echo "000")"
  else
    code="$(curl -s -o /dev/null -w "%{http_code}" --max-time 20 \
      -X POST "${TARGET_URL}/v1/chat/completions" \
      -H "Content-Type: application/json" \
      -d "$PAYLOAD" || echo "000")"
  fi
  if [ "$code" = "200" ]; then
    printf "[%s] req=%d status=%s OK\n" "$(date +%H:%M:%S)" "$total" "$code"
  else
    failed=$((failed + 1))
    printf "[%s] req=%d status=%s FAIL\n" "$(date +%H:%M:%S)" "$total" "$code"
  fi
  sleep "$INTERVAL_SECONDS"
done
