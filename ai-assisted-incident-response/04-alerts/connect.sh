#!/usr/bin/env bash
# Connects the alert summariser to the lab. Run it once before
# docker compose up -d summariser, and again when the token runs out (24 hours):
#   1. a read-only ServiceAccount (summariser-rbac.yaml), its token and the
#      cluster's CA certificate in out/, for the summariser's calls to the API server
#   2. the webhook: helm upgrade with webhook.yaml, so shop-oncall posts its alerts
#      to the summariser
#   3. a wait until Alertmanager has loaded the webhook
#
#   ./connect.sh
#
# ./load-rules.sh upgrades the release without webhook.yaml, which removes the
# webhook again: run ./connect.sh after it.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab
CHART_VERSION=31.2.0   # the chart version ../01-lab-setup/setup.sh installed
AM=/api/v1/namespaces/monitoring/services/prometheus-alertmanager:9093/proxy

fail() { echo "FAILED: $*" >&2; exit 1; }

helm status prometheus --namespace monitoring --kube-context "$CTX" >/dev/null 2>&1 \
  || fail "no Helm release prometheus in namespace monitoring: start Docker, then run ../01-lab-setup/setup.sh"

echo "== step 1/3: a read-only identity for the summariser"
kubectl --context "$CTX" apply -f summariser-rbac.yaml >/dev/null
mkdir -p out
kubectl --context "$CTX" -n monitoring create token alert-summariser --duration=24h > out/token
kubectl --context "$CTX" -n monitoring get configmap kube-root-ca.crt -o jsonpath='{.data.ca\.crt}' > out/ca.crt
echo "ServiceAccount alert-summariser: token (24 hours) and CA certificate written to out/"

echo "== step 2/3: give shop-oncall a webhook to the summariser"
helm upgrade prometheus prometheus-community/prometheus --version "$CHART_VERSION" \
  --namespace monitoring --kube-context "$CTX" \
  --values ../01-lab-setup/monitoring-values.yaml --values alert-rules.yaml --values webhook.yaml >/dev/null
echo "release prometheus upgraded: shop-oncall posts to http://incident-lab-summariser:9095/alert"

# As in load-rules.sh, Alertmanager takes a minute or two to pick up the changed config.
echo "== step 3/3: wait for Alertmanager to load the webhook (usually 1 to 2 minutes)"
for _ in $(seq 48); do   # 48 tries, 5 seconds apart: 4 minutes
  if kubectl --context "$CTX" get --raw "$AM/api/v2/status" 2>/dev/null | python3 alerts.py webhook; then
    echo "Connected. Start the summariser: docker compose up -d summariser"
    exit 0
  fi
  sleep 5
done
fail "Alertmanager has not loaded the webhook after 4 minutes: look at
  kubectl --context $CTX -n monitoring logs statefulset/prometheus-alertmanager"
