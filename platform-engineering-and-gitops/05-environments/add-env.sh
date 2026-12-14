#!/usr/bin/env bash
set -euo pipefail

ENV_NAME="${1:-qa}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

GITEA_PORT="3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
REPO_NAME="apps"

if ! [[ "${ENV_NAME}" =~ ^[a-z0-9]([-a-z0-9]*[a-z0-9])?$ ]]; then
  echo "Usage: $0 <lowercase-dns-env-name>" >&2
  exit 1
fi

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
  kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http "${GITEA_PORT}:3000" >/tmp/gitea-pf-05.log 2>&1 &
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

ENV_ROOT="${TMP_REPO}/repo/environments"
mkdir -p "${ENV_ROOT}"

# Seed base/ and dev, staging, prod overlays the first time this script runs.
if [ ! -d "${ENV_ROOT}/base" ]; then
  echo "Copying base/ manifests into environments/base/..."
  cp -r "${SCRIPT_DIR}/base" "${ENV_ROOT}/base"
fi
for env in dev staging prod; do
  if [ ! -d "${ENV_ROOT}/overlays/${env}" ]; then
    echo "Copying overlays/${env}/ into environments/overlays/${env}/..."
    mkdir -p "${ENV_ROOT}/overlays"
    cp -r "${SCRIPT_DIR}/overlays/${env}" "${ENV_ROOT}/overlays/${env}"
  fi
done

TARGET_DIR="${ENV_ROOT}/overlays/${ENV_NAME}"
if [ -d "${TARGET_DIR}" ]; then
  echo "Environment folder 'environments/overlays/${ENV_NAME}' already exists in Git."
else
  mkdir -p "${TARGET_DIR}"
  cat > "${TARGET_DIR}/kustomization.yaml" <<EOF
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ${ENV_NAME}
resources:
  - ../../base
replicas:
  - name: demo-web
    count: 1
images:
  - name: nginx
    newTag: 1.28.3-alpine
labels:
  - pairs:
      env: ${ENV_NAME}
    includeSelectors: false
    includeTemplates: true
EOF
  echo "Created environments/overlays/${ENV_NAME}/kustomization.yaml."
fi

git -C "${TMP_REPO}/repo" config user.name "Lab Admin"
git -C "${TMP_REPO}/repo" config user.email "${GITEA_EMAIL}"
git -C "${TMP_REPO}/repo" add environments

if git -C "${TMP_REPO}/repo" diff --cached --quiet; then
  echo "No new changes to commit in environments/."
else
  git -C "${TMP_REPO}/repo" commit -m "Add ${ENV_NAME} environment overlay" >/dev/null
  git -C "${TMP_REPO}/repo" push origin main >/dev/null
  echo "Pushed environments/ overlays (including ${ENV_NAME}) to Gitea."
fi

echo ""
echo "The ApplicationSet polls Git every 30 seconds in this lab."
echo "Wait about 30 seconds, then check:"
echo "  kubectl get applications -n argocd"
echo "  kubectl get pods -n ${ENV_NAME}"
