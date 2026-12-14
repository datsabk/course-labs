#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Applying ServiceMonitor for svc/llm..."
kubectl apply -f "$SCRIPT_DIR/servicemonitor.yaml"

echo "==> Importing Grafana dashboard ConfigMap into namespace monitoring..."
kubectl create configmap llm-inference-dashboard \
  --from-file=llm-inference-latency.json="$SCRIPT_DIR/dashboard.json" \
  --namespace=monitoring \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl label configmap llm-inference-dashboard \
  --namespace=monitoring \
  grafana_dashboard="1" \
  --overwrite

echo "==> Applying PrometheusRule alerts into namespace monitoring..."
kubectl apply -f "$SCRIPT_DIR/alert-rule.yaml"

echo "==> Done. Open Grafana on http://127.0.0.1:3000 (see README.md) and search for 'LLM Inference Latency & Throughput'."
