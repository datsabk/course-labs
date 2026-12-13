#!/usr/bin/env bash
# The capstone: a timed incident drill, from a surprise fault to recovery.
#   1. checks that the lab is ready: shop healthy, alert rules and webhook loaded,
#      the summariser and Ollama answering, and no page alert firing yet
#   2. drill.py injects a random fault from ../04-alerts/break.sh, then times
#      detect, the AI summary, your diagnosis and recovery
#
#   ./drill.sh           # with AI: the AI summary is shown when it arrives
#   ./drill.sh --no-ai   # without AI: the summary stays hidden, and you triage by hand
#
# Leave it running in one terminal and work in a second one. The only change it makes
# to the cluster is the fault; the fix is yours.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab            # every command names the lab's context, never your current one
PROM=/api/v1/namespaces/monitoring/services/prometheus-server:80/proxy
AM=/api/v1/namespaces/monitoring/services/prometheus-alertmanager:9093/proxy

fail() { echo "FAILED: $*" >&2; exit 1; }
usage() { echo "usage: ./drill.sh [--no-ai]" >&2; exit 2; }

[ $# -le 1 ] || usage
case "${1:-}" in
  "")      mode=ai ;;
  --no-ai) mode=no-ai ;;
  *)       usage ;;
esac

echo "== check: is the lab ready for a drill?"
kubectl --context "$CTX" -n shop get deployment checkout >/dev/null 2>&1 \
  || fail "cannot reach the shop app: start Docker, then run ../01-lab-setup/check.sh"
# A Deployment on the Recreate strategy still carries a fault (or a fix made by hand).
active="$(kubectl --context "$CTX" -n shop get deployments \
  -o jsonpath='{.items[?(@.spec.strategy.type=="Recreate")].metadata.name}')"
[ -z "$active" ] || fail "an earlier fault or fix is still in: $active. Run ../01-lab-setup/reset.sh first"
kubectl --context "$CTX" -n shop wait --for=condition=Ready pod --all --timeout=60s >/dev/null 2>&1 \
  || fail "a shop pod is not ready: run ../01-lab-setup/reset.sh"
kubectl --context "$CTX" get --raw "$PROM/api/v1/rules?type=alert" 2>/dev/null \
  | python3 ../04-alerts/alerts.py loaded >/dev/null \
  || fail "the shop alert rules are not loaded: run ../04-alerts/load-rules.sh, then ../04-alerts/connect.sh"
kubectl --context "$CTX" get --raw "$AM/api/v2/status" 2>/dev/null \
  | python3 ../04-alerts/alerts.py webhook >/dev/null \
  || fail "Alertmanager has no webhook to the summariser: run ../04-alerts/connect.sh"
curl -fsS http://127.0.0.1:9095/healthz >/dev/null 2>&1 \
  || fail "the summariser is not answering on port 9095: in ../04-alerts, run docker compose up -d summariser"
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: open the Ollama app or run 'ollama serve'"
echo "lab ready: shop healthy, rules and webhook loaded, summariser and Ollama answering"

exec python3 drill.py "$mode"
