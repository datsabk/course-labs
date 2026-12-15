#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Checking cluster context..."
CURRENT_CTX="$(kubectl config current-context 2>/dev/null || true)"
if [ "${CURRENT_CTX}" != "kind-policy-lab" ]; then
  echo "Expected kubectl context 'kind-policy-lab', got '${CURRENT_CTX:-<none>}'." >&2
  echo "Switch to kind-policy-lab first (kubectl config use-context kind-policy-lab)." >&2
  exit 1
fi

echo "Checking cluster access..."
kubectl get nodes >/dev/null

echo "Applying sample namespaces and workloads..."
kubectl apply -f "${SCRIPT_DIR}/workloads/namespaces.yaml"
kubectl apply -f "${SCRIPT_DIR}/workloads/apps.yaml"

echo "Applying Kyverno policies in Audit mode..."
kubectl apply -f "${SCRIPT_DIR}/policies/"

echo "Waiting 15 seconds for the reports controller to scan existing workloads..."
sleep 15

echo "Done. Run 'kubectl get policyreports -A' to inspect the reports."
