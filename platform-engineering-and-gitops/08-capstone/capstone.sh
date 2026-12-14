#!/usr/bin/env bash
set -euo pipefail

# Sets up the capstone golden path:
# 1. Creates the 'platform-services' organization in local Gitea
# 2. Pushes the extended Backstage template and skeleton to platform-templates
# 3. Applies the platform-services ApplicationSet in Argo CD
# 4. Registers the capstone template in Backstage

GITEA_URL="http://127.0.0.1:3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
GITEA_ORG="platform-services"
TEMPLATE_REPO="platform-templates"
BACKSTAGE_BACKEND="http://127.0.0.1:7007"
BACKSTAGE_FRONTEND="http://127.0.0.1:3001"
ARGOCD_URL="https://127.0.0.1:8080"
LAB_TOKEN="lab-local-catalog-token"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE_LAB_DIR="${SCRIPT_DIR}/../07-template"

for cmd in git curl kubectl; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Error: ${cmd} is required." >&2
    exit 1
  fi
done

EXPECTED_CONTEXT="kind-gitops-lab"
CURRENT_CONTEXT="$(kubectl config current-context 2>/dev/null || true)"
if [ "${CURRENT_CONTEXT}" != "${EXPECTED_CONTEXT}" ]; then
  echo "Error: expected kubectl context '${EXPECTED_CONTEXT}', got '${CURRENT_CONTEXT:-none}'. Run: kubectl config use-context ${EXPECTED_CONTEXT}" >&2
  exit 1
fi

if ! curl -sf "${GITEA_URL}/api/v1/version" >/dev/null 2>&1; then
  echo "Error: Gitea is not reachable at ${GITEA_URL}." >&2
  echo "Run this in another terminal first:" >&2
  echo "  kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http 3000:3000" >&2
  exit 1
fi

if ! curl -sf "${BACKSTAGE_BACKEND}/.backstage/health/v1/readiness" >/dev/null 2>&1; then
  echo "Error: Backstage backend is not reachable at ${BACKSTAGE_BACKEND}." >&2
  echo "Start it from ../06-backstage with: ./start.sh" >&2
  exit 1
fi

echo "1/4 Creating '${GITEA_ORG}' organization in Gitea (if needed)..."
ORG_STATUS="$(curl -s -o /dev/null -w "%{http_code}" \
  -u "${GITEA_USER}:${GITEA_PASS}" \
  "${GITEA_URL}/api/v1/orgs/${GITEA_ORG}")"

if [ "${ORG_STATUS}" = "404" ]; then
  curl -sf -u "${GITEA_USER}:${GITEA_PASS}" \
    -X POST "${GITEA_URL}/api/v1/orgs" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"${GITEA_ORG}\",\"visibility\":\"public\",\"description\":\"Golden path services watched by Argo CD\"}" >/dev/null
  echo "Created organization ${GITEA_URL}/${GITEA_ORG}."
else
  echo "Organization '${GITEA_ORG}' already exists."
fi

echo "2/4 Ensuring Gitea scaffolder plugin is enabled and pushing capstone template..."
if [ -x "${TEMPLATE_LAB_DIR}/install-template.sh" ]; then
  "${TEMPLATE_LAB_DIR}/install-template.sh" >/dev/null
fi

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

cp "${SCRIPT_DIR}/template.yaml" "${TMP_DIR}/capstone-template.yaml"
cp -R "${SCRIPT_DIR}/skeleton" "${TMP_DIR}/capstone-skeleton"

# Keep the lesson 15 template alongside the capstone template in the same repo.
git clone --quiet "http://${GITEA_USER}:${GITEA_PASS}@127.0.0.1:3000/${GITEA_USER}/${TEMPLATE_REPO}.git" "${TMP_DIR}/repo"
rm -rf "${TMP_DIR}/repo/capstone"
mkdir -p "${TMP_DIR}/repo/capstone"
cp "${TMP_DIR}/capstone-template.yaml" "${TMP_DIR}/repo/capstone/template.yaml"
cp -R "${TMP_DIR}/capstone-skeleton" "${TMP_DIR}/repo/capstone/skeleton"

git -C "${TMP_DIR}/repo" config user.name "Lab Admin"
git -C "${TMP_DIR}/repo" config user.email "${GITEA_EMAIL}"
git -C "${TMP_DIR}/repo" add capstone
if ! git -C "${TMP_DIR}/repo" diff --cached --quiet; then
  git -C "${TMP_DIR}/repo" commit -m "Add capstone deployed service template" >/dev/null
  git -C "${TMP_DIR}/repo" push -u origin main >/dev/null 2>&1
  echo "Pushed capstone/template.yaml and capstone/skeleton/ to ${TEMPLATE_REPO}."
else
  echo "Capstone template is already up to date in ${TEMPLATE_REPO}."
fi

echo "3/4 Applying platform-services ApplicationSet in Argo CD..."
kubectl apply -f "${SCRIPT_DIR}/applicationset.yaml"

echo "4/4 Registering capstone template in Backstage..."
TEMPLATE_URL="${GITEA_URL}/${GITEA_USER}/${TEMPLATE_REPO}/src/branch/main/capstone/template.yaml"
HTTP_STATUS="$(curl -s -o "${TMP_DIR}/resp.json" -w "%{http_code}" \
  -X POST "${BACKSTAGE_BACKEND}/api/catalog/locations" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${LAB_TOKEN}" \
  -d "{\"type\":\"url\",\"target\":\"${TEMPLATE_URL}\"}")"

if [ "${HTTP_STATUS}" = "201" ] || [ "${HTTP_STATUS}" = "200" ]; then
  echo "Registered 'python-service-deployed-template' in Backstage."
elif [ "${HTTP_STATUS}" = "409" ]; then
  echo "Capstone template location is already registered in Backstage (HTTP 409)."
else
  echo "Error: Backstage returned HTTP ${HTTP_STATUS}:" >&2
  cat "${TMP_DIR}/resp.json" >&2
  echo "" >&2
  exit 1
fi

echo ""
echo "Done. Next steps:"
echo "  1. Open Backstage Create: ${BACKSTAGE_FRONTEND}/create"
echo "  2. Choose 'Deployed Service Template (Capstone)'"
echo "  3. Create a service named 'payments' in org '${GITEA_ORG}'"
echo "  4. Watch Argo CD deploy it: ${ARGOCD_URL}"
