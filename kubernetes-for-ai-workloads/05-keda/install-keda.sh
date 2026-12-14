#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

NAMESPACE="keda"
RELEASE_NAME="keda"
CHART_VERSION="2.21.1"

echo "==> Checking required tools"
for cmd in helm kubectl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: '$cmd' is not installed or not in PATH." >&2
    exit 1
  fi
done

echo "==> Checking Kubernetes cluster connection"
kubectl cluster-info >/dev/null 2>&1 || {
  echo "ERROR: Cannot reach your Kubernetes cluster. Check that your kind cluster 'ai-lab' is running." >&2
  exit 1
}

echo "==> Adding and updating kedacore Helm repository"
helm repo add kedacore https://kedacore.github.io/charts --force-update >/dev/null
helm repo update kedacore >/dev/null

echo "==> Installing KEDA ($CHART_VERSION) in namespace '$NAMESPACE'"
helm upgrade --install "$RELEASE_NAME" kedacore/keda \
  --version "$CHART_VERSION" \
  --namespace "$NAMESPACE" \
  --create-namespace \
  --wait \
  --timeout 5m

echo "==> Checking KEDA pods"
kubectl get pods -n "$NAMESPACE"

echo "==> Checking external metrics API service"
kubectl get apiservice v1beta1.external.metrics.k8s.io

echo "==> KEDA installation complete."
