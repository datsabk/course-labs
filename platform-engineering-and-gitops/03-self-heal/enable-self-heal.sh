#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_FILE="${SCRIPT_DIR}/application.yaml"

if ! command -v kubectl >/dev/null 2>&1; then
  echo "Missing required command: kubectl" >&2
  exit 1
fi

EXPECTED_CONTEXT="kind-gitops-lab"
CURRENT_CONTEXT="$(kubectl config current-context 2>/dev/null || true)"
if [ "${CURRENT_CONTEXT}" != "${EXPECTED_CONTEXT}" ]; then
  echo "Expected kubectl context '${EXPECTED_CONTEXT}', got '${CURRENT_CONTEXT:-none}'. Run: kubectl config use-context ${EXPECTED_CONTEXT}" >&2
  exit 1
fi

if ! kubectl get namespace argocd >/dev/null 2>&1; then
  echo "Namespace 'argocd' not found. Is 01-lab-setup running?" >&2
  exit 1
fi

if ! kubectl get application demo-web -n argocd >/dev/null 2>&1; then
  echo "Application 'demo-web' not found in namespace 'argocd'."
  echo "Creating it from ${APP_FILE} with selfHeal and prune enabled..."
else
  echo "Updating Application 'demo-web' to enable selfHeal and prune..."
fi

kubectl apply -f "${APP_FILE}"

echo ""
echo "Current syncPolicy on demo-web:"
kubectl get application demo-web -n argocd -o jsonpath='{.spec.syncPolicy}'
echo ""
echo ""
echo "Try causing drift now (assuming Git has replicas: 3):"
echo "  kubectl scale deploy/demo-web --replicas=1"
echo "  kubectl get application demo-web -n argocd"
echo "  kubectl get pods -l app=demo-web"
