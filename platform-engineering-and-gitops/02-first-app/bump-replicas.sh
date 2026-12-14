#!/usr/bin/env bash
set -euo pipefail

REPLICAS="${1:-3}"
GITEA_PORT="3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
REPO_NAME="apps"

if ! [[ "${REPLICAS}" =~ ^[1-9][0-9]*$ ]]; then
  echo "Usage: $0 <positive-integer-replicas>" >&2
  exit 1
fi

for cmd in kubectl git curl sed; do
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
  kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http "${GITEA_PORT}:3000" >/tmp/gitea-pf-02.log 2>&1 &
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

DEPLOY_FILE="${TMP_REPO}/repo/deployment.yaml"
if [ ! -f "${DEPLOY_FILE}" ]; then
  echo "deployment.yaml not found in '${REPO_NAME}' repository." >&2
  exit 1
fi

sed "s/^  replicas: .*/  replicas: ${REPLICAS}/" "${DEPLOY_FILE}" > "${DEPLOY_FILE}.tmp"
mv "${DEPLOY_FILE}.tmp" "${DEPLOY_FILE}"

if git -C "${TMP_REPO}/repo" diff --quiet deployment.yaml; then
  echo "demo-web is already set to ${REPLICAS} replica(s) in Git."
  exit 0
fi

git -C "${TMP_REPO}/repo" config user.name "Lab Admin"
git -C "${TMP_REPO}/repo" config user.email "${GITEA_EMAIL}"
git -C "${TMP_REPO}/repo" add deployment.yaml
git -C "${TMP_REPO}/repo" commit -m "Scale demo-web to ${REPLICAS} replicas" >/dev/null
git -C "${TMP_REPO}/repo" push origin main >/dev/null

echo "Committed and pushed: replicas=${REPLICAS} in deployment.yaml."
echo "Argo CD polls every 3 minutes by default. Check status with:"
echo "  kubectl get application demo-web -n argocd"
echo "  kubectl get pods -l app=demo-web"
