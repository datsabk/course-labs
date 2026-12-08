#!/usr/bin/env bash
# Repairs the demo app after ./break-app.sh. Run it in this folder: ./fix-app.sh
# It applies the original ../01-lab-setup/demo-app.yaml again, which puts --port=9898 back, and waits until the
# Deployment has two ready pods. The crashing pod is removed by the rollout. Safe to run any time.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KUBECTL=(kubectl --context kind-lab)           # you, as the cluster admin

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

"${KUBECTL[@]}" apply -f "$HERE/../01-lab-setup/demo-app.yaml" \
  || fail "could not apply demo-app.yaml: run ../01-lab-setup/check.sh"
"${KUBECTL[@]}" -n shop rollout status deployment/checkout --timeout=180s \
  || fail "checkout did not become ready: run kubectl --context kind-lab -n shop get pods"
echo "Fixed: checkout is back to --port=9898 with two ready pods."
