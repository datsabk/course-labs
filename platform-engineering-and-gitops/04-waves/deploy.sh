#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFESTS_DIR="${SCRIPT_DIR}/manifests"
APP_FILE="${SCRIPT_DIR}/application.yaml"

GITEA_PORT="3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
REPO_NAME="apps"

for cmd in kubectl git curl; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Missing required command: ${cmd}" >&2
    exit 1
  fi
done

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

PF_PID=""
TMP_REPO=""
cleanup() {
  if [ -n "${PF_PID}" ]; then
    kill "${PF_PID}" >/dev/null 2>&1 || true
  fi
  if [ -n "${TMP_REPO}" ] && [ -d "${TMP_REPO}" ]; then
    rm -rf "${TMP_REPO}"
  fi
}
trap cleanup EXIT

if ! curl -sf "http://127.0.0.1:${GITEA_PORT}/api/v1/version" >/dev/null 2>&1; then
  echo "Temporarily forwarding Gitea to 127.0.0.1:${GITEA_PORT}..."
  kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http "${GITEA_PORT}:3000" >/tmp/gitea-pf-04.log 2>&1 &
  PF_PID=$!
  for _ in $(seq 1 30); do
    if curl -sf "http://127.0.0.1:${GITEA_PORT}/api/v1/version" >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi

if ! curl -sf "http://127.0.0.1:${GITEA_PORT}/api/v1/version" >/dev/null 2>&1; then
  echo "Could not reach Gitea at http://127.0.0.1:${GITEA_PORT}. Is 01-lab-setup running?" >&2
  exit 1
fi

TMP_REPO="$(mktemp -d)"
REMOTE_URL="http://${GITEA_USER}:${GITEA_PASS}@127.0.0.1:${GITEA_PORT}/${GITEA_USER}/${REPO_NAME}.git"

echo "Cloning '${REPO_NAME}' from Gitea..."
git clone --branch main "${REMOTE_URL}" "${TMP_REPO}/repo" >/dev/null 2>&1

mkdir -p "${TMP_REPO}/repo/waves"
cp "${MANIFESTS_DIR}"/*.yaml "${TMP_REPO}/repo/waves/"

git -C "${TMP_REPO}/repo" config user.name "Lab Admin"
git -C "${TMP_REPO}/repo" config user.email "${GITEA_EMAIL}"
git -C "${TMP_REPO}/repo" add waves

if git -C "${TMP_REPO}/repo" diff --cached --quiet; then
  echo "waves/ manifests are already up to date in Gitea."
else
  git -C "${TMP_REPO}/repo" commit -m "Add three-wave deploy manifests" >/dev/null
  git -C "${TMP_REPO}/repo" push origin main >/dev/null
  echo "Pushed waves/ manifests to Gitea."
fi

echo "Applying Argo CD Application 'waves-demo'..."
kubectl apply -f "${APP_FILE}"

echo ""
echo "Open the Argo CD UI at https://127.0.0.1:8080 and click 'waves-demo'."
echo "Check the migration Job and app status with:"
echo "  kubectl get application waves-demo -n argocd"
echo "  kubectl get jobs"
echo "  kubectl get pods -l app=waves-app"
