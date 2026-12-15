#!/usr/bin/env bash
set -euo pipefail

echo "Checking cluster context..."
CURRENT_CTX="$(kubectl config current-context 2>/dev/null || true)"
if [ "${CURRENT_CTX}" != "kind-policy-lab" ]; then
  echo "Expected kubectl context 'kind-policy-lab', got '${CURRENT_CTX:-<none>}'." >&2
  echo "Switch to kind-policy-lab first (kubectl config use-context kind-policy-lab)." >&2
  exit 1
fi

echo "==> Applying policies from policies/"
kubectl apply -f policies/

echo "==> Waiting for policies to become Ready"
kubectl wait --for=condition=Ready clusterpolicy/require-requests-limits --timeout=60s
kubectl wait --for=condition=Ready clusterpolicy/restrict-image-registries --timeout=60s
kubectl wait --for=condition=Ready clusterpolicy/disallow-latest-tag --timeout=60s

failures=0

for manifest in \
  examples/bad-no-limits.yaml \
  examples/bad-untrusted-registry.yaml \
  examples/bad-latest-tag.yaml; do
  echo ""
  echo "==> Testing $manifest (expect rejection)"
  if output=$(kubectl apply -f "$manifest" 2>&1); then
    echo "UNEXPECTED PASS: $manifest was accepted"
    echo "$output"
    failures=$((failures + 1))
  else
    echo "BLOCKED as expected:"
    echo "$output"
  fi
done

echo ""
echo "==> Testing examples/good-pod.yaml (expect acceptance)"
kubectl apply -f examples/good-pod.yaml

if [ "$failures" -ne 0 ]; then
  echo ""
  echo "FAIL: $failures bad manifest(s) were not rejected."
  exit 1
fi

echo ""
echo "PASS: all bad manifests rejected and good-pod accepted."
