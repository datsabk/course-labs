#!/usr/bin/env bash
# Checks the incident lab and changes nothing: the shop pods, Prometheus and
# Alertmanager (through a short-lived port-forward), and the local model.
# Run it whenever you come back to the course, for example after a reboot.
#
#   ./check.sh
#   PROM_PORT=19090 ./check.sh   # if something else already uses port 9090
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab
MODEL="${MODEL:-llama3.2:3b}"
PROM_PORT="${PROM_PORT:-9090}"

fail() { echo "FAILED: $*" >&2; exit 1; }

echo "== check 1/3: shop app pods"
kubectl --context "$CTX" get nodes >/dev/null 2>&1 \
  || fail "cannot reach the cluster: start Docker, check 'kind get clusters', then run ./setup.sh"
kubectl --context "$CTX" -n shop get pods
kubectl --context "$CTX" -n shop wait --for=condition=Ready pod --all --timeout=90s >/dev/null \
  || fail "a shop pod is not ready: run ./reset.sh to put the app back"
echo "shop: every pod is Running and ready"

echo "== check 2/3: Prometheus and Alertmanager"
kubectl --context "$CTX" -n monitoring wait --for=condition=Ready pod --all --timeout=90s >/dev/null \
  || fail "a monitoring pod is not ready: look at kubectl get pods -n monitoring"
# The port-forward listens on 127.0.0.1 only, and stops when this script ends.
kubectl --context "$CTX" -n monitoring port-forward --address 127.0.0.1 \
  svc/prometheus-server "$PROM_PORT:80" >/dev/null 2>&1 &
PF_PID=$!
trap 'kill "$PF_PID" 2>/dev/null || true' EXIT
sleep 2
kill -0 "$PF_PID" 2>/dev/null \
  || fail "the port-forward stopped: is port $PROM_PORT in use? Try PROM_PORT=19090 ./check.sh"
echo "prometheus: port-forward on http://127.0.0.1:$PROM_PORT"
python3 checks.py prometheus "http://127.0.0.1:$PROM_PORT" \
  || fail "Prometheus is not ready yet: wait a minute, then run ./check.sh again"

echo "== check 3/3: local model"
python3 checks.py model "$MODEL" \
  || fail "the model did not answer: is Ollama running, and does 'ollama list' show $MODEL?"

echo "All checks passed: shop app Running, Prometheus answering on its port-forward, $MODEL answered the test prompt."
