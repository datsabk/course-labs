#!/usr/bin/env bash
set -euo pipefail

CLUSTER_NAME="gitops-lab"
if kind get clusters | grep -qx "${CLUSTER_NAME}"; then
  kind delete cluster --name "${CLUSTER_NAME}"
  echo "Deleted kind cluster '${CLUSTER_NAME}'."
else
  echo "No kind cluster named '${CLUSTER_NAME}' found."
fi
