#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

CLUSTER_NAME="ai-lab"
NAMESPACE="monitoring"
RELEASE_NAME="monitoring"
CHART_VERSION="94.7.0"
MODEL_IMAGE="ghcr.io/ggml-org/llama.cpp:server-b13235"
MODEL_DIR="$SCRIPT_DIR/models"
MODEL_FILE="qwen2.5-0.5b-instruct-q4_k_m.gguf"
MODEL_URL="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/${MODEL_FILE}"

echo "==> Checking required tools"
for cmd in docker kind kubectl helm curl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: '$cmd' is not installed or not in PATH." >&2
    exit 1
  fi
done
docker info >/dev/null 2>&1 || {
  echo "ERROR: Docker daemon is not running. Start Docker and try again." >&2
  exit 1
}

echo "==> Preparing model file ($MODEL_FILE)"
mkdir -p "$MODEL_DIR"
if [ ! -f "$MODEL_DIR/$MODEL_FILE" ]; then
  curl -fL --progress-bar -o "$MODEL_DIR/$MODEL_FILE.part" "$MODEL_URL"
  mv "$MODEL_DIR/$MODEL_FILE.part" "$MODEL_DIR/$MODEL_FILE"
else
  echo "Model file already present at $MODEL_DIR/$MODEL_FILE"
fi

echo "==> Creating kind cluster '$CLUSTER_NAME' (if missing)"
if kind get clusters | grep -qx "$CLUSTER_NAME"; then
  echo "Cluster '$CLUSTER_NAME' already exists; reusing it."
else
  kind create cluster --config "$SCRIPT_DIR/kind-config.yaml"
fi

echo "==> Waiting for node to report Ready"
kubectl wait --for=condition=Ready node/"${CLUSTER_NAME}-control-plane" --timeout=120s

echo "==> Pre-pulling model server image and loading into kind"
docker pull "$MODEL_IMAGE"
kind load docker-image "$MODEL_IMAGE" --name "$CLUSTER_NAME"

echo "==> Installing kube-prometheus-stack ($CHART_VERSION) via Helm"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update >/dev/null
helm repo update prometheus-community >/dev/null
helm upgrade --install "$RELEASE_NAME" prometheus-community/kube-prometheus-stack \
  --version "$CHART_VERSION" \
  --namespace "$NAMESPACE" \
  --create-namespace \
  -f "$SCRIPT_DIR/values-monitoring.yaml" \
  --wait \
  --timeout 5m

echo "==> Checking cluster nodes"
kubectl get nodes

echo "==> Checking monitoring pods"
kubectl get pods -n "$NAMESPACE"

echo "==> Checking node allocatable memory and CPU"
kubectl get node "${CLUSTER_NAME}-control-plane" \
  -o jsonpath='Allocatable CPU: {.status.allocatable.cpu}{"\n"}Allocatable Memory: {.status.allocatable.memory}{"\n"}'

echo "==> Checking free disk inside kind node"
docker exec "${CLUSTER_NAME}-control-plane" df -h /

echo "==> Checking mounted model file inside kind node"
docker exec "${CLUSTER_NAME}-control-plane" ls -lh "/models/$MODEL_FILE"

echo "==> Lab setup complete."
