#!/usr/bin/env bash
set -euo pipefail

CLUSTER_NAME="policy-lab"
KYVERNO_CHART_VERSION="3.9.2"
KYVERNO_NAMESPACE="kyverno"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

require_cmd() {
  local cmd="$1"
  local hint="$2"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Missing required command: $cmd"
    echo "Install hint: $hint"
    exit 1
  fi
}

require_cmd docker "Start Docker Desktop or install Docker Engine"
require_cmd kind "https://kind.sigs.k8s.io/docs/user/quick-start/"
require_cmd kubectl "https://kubernetes.io/docs/tasks/tools/"
require_cmd helm "https://helm.sh/docs/intro/install/"

echo "==> Checking kind cluster: ${CLUSTER_NAME}"
if kind get clusters | grep -qx "${CLUSTER_NAME}"; then
  echo "Cluster ${CLUSTER_NAME} already exists; reusing it."
  kubectl config use-context "kind-${CLUSTER_NAME}"
else
  kind create cluster --config "${SCRIPT_DIR}/kind-config.yaml"
fi

echo "==> Installing Kyverno Helm chart ${KYVERNO_CHART_VERSION}"
helm repo add kyverno https://kyverno.github.io/kyverno/ >/dev/null 2>&1 || true
helm repo update kyverno >/dev/null
helm upgrade --install kyverno kyverno/kyverno \
  --namespace "${KYVERNO_NAMESPACE}" \
  --create-namespace \
  --version "${KYVERNO_CHART_VERSION}" \
  --wait

echo "==> Deploying sample apps into lab-apps namespace"
kubectl apply -f "${SCRIPT_DIR}/sample-apps/"

echo "==> Kyverno pods"
kubectl get pods -n "${KYVERNO_NAMESPACE}"

echo "==> Kyverno webhooks"
kubectl get validatingwebhookconfigurations | grep kyverno || true
kubectl get mutatingwebhookconfigurations | grep kyverno || true

echo "==> Sample apps"
kubectl get deployments -n lab-apps

echo "==> CLI versions"
if command -v kyverno >/dev/null 2>&1; then
  kyverno version
else
  echo "Kyverno CLI not found. Download pinned v1.19.2 tarball from: https://github.com/kyverno/kyverno/releases/tag/v1.19.2"
fi

if command -v conftest >/dev/null 2>&1; then
  conftest --version
else
  echo "conftest not found. Download pinned v0.71.1 tarball from: https://github.com/open-policy-agent/conftest/releases/tag/v0.71.1"
fi
