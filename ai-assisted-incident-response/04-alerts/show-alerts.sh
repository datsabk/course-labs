#!/usr/bin/env bash
# Prints what the alert rules see right now and changes nothing: each shop rule's
# state in Prometheus (inactive, pending or firing), then every alert Alertmanager
# holds, with its receiver, labels and annotations. Run it as often as you like.
#
#   ./show-alerts.sh
#
# It reads both APIs through the Kubernetes API server (kubectl get --raw), so it
# works with or without your port-forwards.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab
PROM=/api/v1/namespaces/monitoring/services/prometheus-server:80/proxy
AM=/api/v1/namespaces/monitoring/services/prometheus-alertmanager:9093/proxy

fail() { echo "FAILED: $*" >&2; exit 1; }

rules="$(kubectl --context "$CTX" get --raw "$PROM/api/v1/rules?type=alert" 2>/dev/null)" \
  || fail "Prometheus did not answer: start Docker, then run ../01-lab-setup/check.sh"
alerts="$(kubectl --context "$CTX" get --raw "$AM/api/v2/alerts" 2>/dev/null)" \
  || fail "Alertmanager did not answer: look at kubectl get pods -n monitoring"

echo "== Prometheus: the rules of group shop ($(date -u +%H:%M:%SZ))"
python3 alerts.py rules <<<"$rules"
echo "== Alertmanager: the alerts it has received"
python3 alerts.py alertmanager <<<"$alerts"
