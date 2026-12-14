#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER_NAME="gitops-lab"
KUBE_CONTEXT="kind-${CLUSTER_NAME}"
ARGOCD_VERSION="v3.6.6"
GITEA_PORT="3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
REPO_NAME="apps"

for cmd in docker kind kubectl git curl; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Missing required command: ${cmd}" >&2
    exit 1
  fi
done

if kind get clusters | grep -qx "${CLUSTER_NAME}"; then
  echo "kind cluster '${CLUSTER_NAME}' already exists, reusing it."
  kubectl config use-context "${KUBE_CONTEXT}"
else
  echo "Creating kind cluster '${CLUSTER_NAME}'..."
  kind create cluster --config "${SCRIPT_DIR}/kind-config.yaml"
fi

CURRENT_CONTEXT="$(kubectl config current-context 2>/dev/null || true)"
if [ "${CURRENT_CONTEXT}" != "${KUBE_CONTEXT}" ]; then
  echo "Error: expected kubectl context '${KUBE_CONTEXT}', got '${CURRENT_CONTEXT:-none}'." >&2
  exit 1
fi

echo "Installing Argo CD ${ARGOCD_VERSION}..."
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -n argocd --server-side --force-conflicts \
  -f "https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml"

echo "Waiting for Argo CD deployments to become ready..."
kubectl rollout status deployment/argocd-server -n argocd --timeout=300s
kubectl rollout status deployment/argocd-repo-server -n argocd --timeout=300s
kubectl rollout status statefulset/argocd-application-controller -n argocd --timeout=300s

echo "Deploying local Gitea server..."
kubectl apply -f "${SCRIPT_DIR}/gitea.yaml"
kubectl rollout status deployment/gitea -n gitea --timeout=180s

echo "Ensuring dummy Gitea admin user '${GITEA_USER}' exists..."
GITEA_POD="$(kubectl get pod -n gitea -l app=gitea -o jsonpath='{.items[0].metadata.name}')"
if ! kubectl exec -n gitea "${GITEA_POD}" -- su-exec 1000:1000 gitea admin user list | grep -q " ${GITEA_USER} "; then
  kubectl exec -n gitea "${GITEA_POD}" -- su-exec 1000:1000 gitea admin user create \
    --admin \
    --username "${GITEA_USER}" \
    --password "${GITEA_PASS}" \
    --email "${GITEA_EMAIL}" \
    --must-change-password=false
fi

echo "Temporarily forwarding Gitea to 127.0.0.1:${GITEA_PORT} to push '${REPO_NAME}' repo..."
kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http "${GITEA_PORT}:3000" >/tmp/gitea-pf.log 2>&1 &
PF_PID=$!
cleanup() {
  kill "${PF_PID}" >/dev/null 2>&1 || true
  if [ -n "${TMP_REPO:-}" ] && [ -d "${TMP_REPO}" ]; then
    rm -rf "${TMP_REPO}"
  fi
}
trap cleanup EXIT

for _ in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:${GITEA_PORT}/api/v1/version" >/dev/null; then
    break
  fi
  sleep 1
done

HTTP_CODE="$(curl -s -o /dev/null -w "%{http_code}" \
  -u "${GITEA_USER}:${GITEA_PASS}" \
  "http://127.0.0.1:${GITEA_PORT}/api/v1/repos/${GITEA_USER}/${REPO_NAME}")"

if [ "${HTTP_CODE}" != "200" ]; then
  echo "Creating '${REPO_NAME}' repository in Gitea..."
  curl -sf -X POST "http://127.0.0.1:${GITEA_PORT}/api/v1/user/repos" \
    -u "${GITEA_USER}:${GITEA_PASS}" \
    -H "Content-Type: application/json" \
    -d "{\"name\":\"${REPO_NAME}\",\"private\":false,\"auto_init\":false}" >/dev/null
fi

REPO_URL="http://${GITEA_USER}:${GITEA_PASS}@127.0.0.1:${GITEA_PORT}/${GITEA_USER}/${REPO_NAME}.git"
if git ls-remote --exit-code --heads "${REPO_URL}" main >/dev/null 2>&1; then
  echo "Repository '${GITEA_USER}/${REPO_NAME}' already has a 'main' branch; keeping existing commits."
else
  TMP_REPO="$(mktemp -d)"
  cp -r "${SCRIPT_DIR}/apps-repo/." "${TMP_REPO}/"
  git -C "${TMP_REPO}" init -b main >/dev/null
  git -C "${TMP_REPO}" config user.name "Lab Admin"
  git -C "${TMP_REPO}" config user.email "${GITEA_EMAIL}"
  git -C "${TMP_REPO}" add .
  git -C "${TMP_REPO}" commit -m "Initial demo-web manifests" >/dev/null
  git -C "${TMP_REPO}" remote add origin "${REPO_URL}"
  git -C "${TMP_REPO}" push -u origin main >/dev/null
fi

echo ""
echo "Lab setup complete."
echo "Next, open two terminals to forward the UIs on localhost:"
echo "  Gitea:   kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http 3000:3000"
echo "  Argo CD: kubectl port-forward --address 127.0.0.1 -n argocd svc/argocd-server 8080:443"
echo ""
echo "Dummy Gitea credentials:   ${GITEA_USER} / ${GITEA_PASS} (http://127.0.0.1:3000)"
echo "Argo CD username:          admin (https://127.0.0.1:8080)"
echo "Argo CD initial password:  kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo"
echo "In-cluster Git URL:        http://gitea-http.gitea.svc.cluster.local:3000/${GITEA_USER}/${REPO_NAME}.git"
