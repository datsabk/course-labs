#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Kyverno CLI unit tests (offline) ==="
kyverno test .

echo
echo "=== 2. conftest Terraform plan checks (offline) ==="
echo "--- Expect PASS: terraform/plan-good.json ---"
conftest test terraform/plan-good.json -p policy/terraform

echo "--- Expect FAIL: terraform/plan-bad.json ---"
if conftest test terraform/plan-bad.json -p policy/terraform; then
  echo "ERROR: bad Terraform plan unexpectedly passed!" >&2
  exit 1
else
  echo "PASS: bad Terraform plan was rejected as expected."
fi

echo
echo "=== 3. Simulated CI PR check: bad vs good Kubernetes manifests ==="
VALIDATING_POLICIES=(
  policies/require-app-label.yaml
  policies/disallow-privileged-containers.yaml
  policies/disallow-host-namespaces.yaml
  policies/require-run-as-nonroot.yaml
  policies/require-requests-limits.yaml
  policies/restrict-image-registries.yaml
  policies/disallow-latest-tag.yaml
)

echo "--- Expect FAIL: workloads/bad-app.yaml ---"
if kyverno apply "${VALIDATING_POLICIES[@]}" --resource workloads/bad-app.yaml; then
  echo "ERROR: bad PR manifest unexpectedly passed!" >&2
  exit 1
else
  echo "PASS: bad PR manifest was rejected as expected."
fi

echo "--- Expect PASS: workloads/good-app.yaml ---"
kyverno apply "${VALIDATING_POLICIES[@]}" --resource workloads/good-app.yaml

echo
echo "=== 4. Cluster rollout: Audit -> PolicyReport -> Fix -> Enforce ==="
if ! command -v kubectl >/dev/null 2>&1; then
  echo "kubectl not found. Skipping cluster rollout step."
  echo "Start policy-lab from 01-lab-setup and re-run ./capstone.sh to run the live Audit/Enforce check."
  exit 0
fi
CURRENT_CTX="$(kubectl config current-context 2>/dev/null || true)"
if [ "${CURRENT_CTX}" != "kind-policy-lab" ]; then
  echo "Current kubectl context is '${CURRENT_CTX:-<none>}', not 'kind-policy-lab'. Skipping cluster rollout step."
  echo "Switch with 'kubectl config use-context kind-policy-lab' and re-run ./capstone.sh to run the live Audit/Enforce check."
  exit 0
fi
if ! kubectl cluster-info >/dev/null 2>&1; then
  echo "Cluster 'kind-policy-lab' is not reachable. Skipping cluster rollout step."
  echo "Start policy-lab from 01-lab-setup and re-run ./capstone.sh to run the live Audit/Enforce check."
  exit 0
fi

kubectl apply -f workloads/namespaces.yaml
kubectl apply -f policies/
kubectl apply -f workloads/bad-app.yaml

echo "Waiting 12 seconds for Kyverno reports controller to scan workloads..."
sleep 12
echo "--- Initial Audit PolicyReport (expect failures) ---"
kubectl get policyreports -n capstone-app || true
kubectl describe policyreport -n capstone-app | head -n 60 || true

echo
echo "Applying fixed workload (workloads/good-app.yaml)..."
kubectl delete -f workloads/bad-app.yaml --ignore-not-found
kubectl apply -f workloads/good-app.yaml
echo "Waiting 12 seconds for rescan..."
sleep 12
echo "--- Remediated Audit PolicyReport (expect zero FAIL) ---"
kubectl get policyreports -n capstone-app || true

echo
echo "Switching validating policies to Enforce..."
for pol in require-app-label disallow-privileged-containers disallow-host-namespaces require-run-as-nonroot require-requests-limits restrict-image-registries disallow-latest-tag; do
  kubectl patch clusterpolicy "$pol" --type=merge -p '{"spec":{"validationFailureAction":"Enforce"}}'
done

echo "--- Verifying Enforce blocks bad-app.yaml ---"
kubectl delete -f workloads/good-app.yaml --ignore-not-found --wait
if APPLY_OUTPUT="$(kubectl apply -f workloads/bad-app.yaml 2>&1)"; then
  echo "${APPLY_OUTPUT}"
  echo "ERROR: bad-app.yaml was admitted while Enforce was active!" >&2
  exit 1
else
  echo "${APPLY_OUTPUT}"
  if echo "${APPLY_OUTPUT}" | grep -qi "denied the request"; then
    echo "PASS: Enforce mode rejected bad-app.yaml at admission."
  else
    echo "ERROR: bad-app.yaml failed, but not due to a Kyverno admission denial." >&2
    exit 1
  fi
fi

echo
echo "Capstone complete. Run 'kubectl delete -f workloads/namespaces.yaml -f policies/' when finished."
