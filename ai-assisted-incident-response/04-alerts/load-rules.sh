#!/usr/bin/env bash
# Loads the lab's alert rules and Alertmanager routes (alert-rules.yaml) into the
# Prometheus release that ../01-lab-setup installed, then waits until Prometheus
# and Alertmanager have read them. Safe to run again after you edit alert-rules.yaml.
#
#   ./load-rules.sh
#
# It reads both APIs through the Kubernetes API server (kubectl get --raw), so it
# needs no port-forward and no free port.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab
CHART_VERSION=31.2.0   # the chart version ../01-lab-setup/setup.sh installed
PROM=/api/v1/namespaces/monitoring/services/prometheus-server:80/proxy
AM=/api/v1/namespaces/monitoring/services/prometheus-alertmanager:9093/proxy

fail() { echo "FAILED: $*" >&2; exit 1; }

helm status prometheus --namespace monitoring --kube-context "$CTX" >/dev/null 2>&1 \
  || fail "no Helm release prometheus in namespace monitoring: start Docker, then run ../01-lab-setup/setup.sh"

echo "== step 1/3: add alert-rules.yaml to the prometheus release"
helm upgrade prometheus prometheus-community/prometheus --version "$CHART_VERSION" \
  --namespace monitoring --kube-context "$CTX" \
  --values ../01-lab-setup/monitoring-values.yaml --values alert-rules.yaml >/dev/null
echo "release prometheus upgraded: the rules and routes are in its ConfigMaps"

# Kubernetes copies a changed ConfigMap into the running pods after a short delay,
# then a reloader container in each pod tells Prometheus or Alertmanager to reload.
echo "== step 2/3: wait for Prometheus and Alertmanager to reload (usually 1 to 2 minutes)"
rules_ok=no routes_ok=no
for _ in $(seq 48); do   # 48 tries, 5 seconds apart: 4 minutes
  if [ "$rules_ok" = no ] && kubectl --context "$CTX" get --raw "$PROM/api/v1/rules?type=alert" 2>/dev/null \
       | python3 alerts.py loaded; then
    rules_ok=yes
  fi
  if [ "$routes_ok" = no ] && kubectl --context "$CTX" get --raw "$AM/api/v2/status" 2>/dev/null \
       | python3 alerts.py routes; then
    routes_ok=yes
  fi
  [ "$rules_ok" = yes ] && [ "$routes_ok" = yes ] && break
  sleep 5
done
if [ "$rules_ok" = no ]; then
  # Name the mistake now: promtool checks the rule file that the pod has.
  echo "Prometheus has not loaded the shop rules after 4 minutes. promtool's check of the rule file:" >&2
  kubectl --context "$CTX" -n monitoring exec deployment/prometheus-server -c prometheus-server -- \
    promtool check rules /etc/config/alerting_rules.yml >&2 || true
  fail "if promtool printed FAILED: above, fix the rule it names in alert-rules.yaml and run ./load-rules.sh again;
  if it printed SUCCESS, read the reloader's log with
  kubectl --context $CTX -n monitoring logs deployment/prometheus-server -c prometheus-server-configmap-reload"
fi
[ "$routes_ok" = yes ] || fail "Alertmanager has not loaded the shop routes after 4 minutes: look at
  kubectl --context $CTX -n monitoring logs statefulset/prometheus-alertmanager"

echo "== step 3/3: check the rule file with promtool, inside the Prometheus pod"
kubectl --context "$CTX" -n monitoring exec deployment/prometheus-server -c prometheus-server -- \
  promtool check rules /etc/config/alerting_rules.yml

echo "Rules loaded. Open the alerts page (see README.md) or run ./show-alerts.sh"
