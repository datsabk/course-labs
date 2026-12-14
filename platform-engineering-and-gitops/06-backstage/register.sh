#!/usr/bin/env bash
set -euo pipefail

# Registers a component's catalog-info.yaml in the local Gitea apps repo
# and adds its URL as a Location in the local Backstage Software Catalog.

COMPONENT_NAME="${1:-web}"
GITEA_URL="http://127.0.0.1:3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
REPO_NAME="apps"
BACKSTAGE_BACKEND="http://127.0.0.1:7007"
BACKSTAGE_FRONTEND="http://127.0.0.1:3001"
LAB_TOKEN="lab-local-catalog-token"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for cmd in git curl; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Error: ${cmd} is required." >&2
    exit 1
  fi
done

if ! curl -sf "${GITEA_URL}/api/v1/version" >/dev/null 2>&1; then
  echo "Error: Gitea is not reachable at ${GITEA_URL}." >&2
  echo "Run this in another terminal first:" >&2
  echo "  kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http 3000:3000" >&2
  exit 1
fi

if ! curl -sf "${BACKSTAGE_BACKEND}/.backstage/health/v1/readiness" >/dev/null 2>&1; then
  echo "Error: Backstage backend is not reachable at ${BACKSTAGE_BACKEND}." >&2
  echo "Start it from this folder with: ./start.sh" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

echo "Cloning ${GITEA_URL}/${GITEA_USER}/${REPO_NAME}.git..."
git clone "http://${GITEA_USER}:${GITEA_PASS}@127.0.0.1:3000/${GITEA_USER}/${REPO_NAME}.git" "${TMP_DIR}/repo" >/dev/null 2>&1

cp "${SCRIPT_DIR}/catalog-info.yaml" "${TMP_DIR}/repo/catalog-info.yaml"
if [ "${COMPONENT_NAME}" != "web" ]; then
  sed -i.bak "s/^  name: web$/  name: ${COMPONENT_NAME}/" "${TMP_DIR}/repo/catalog-info.yaml"
  rm -f "${TMP_DIR}/repo/catalog-info.yaml.bak"
fi

git -C "${TMP_DIR}/repo" config user.name "Lab Admin"
git -C "${TMP_DIR}/repo" config user.email "${GITEA_EMAIL}"

if [ -n "$(git -C "${TMP_DIR}/repo" status --porcelain catalog-info.yaml)" ]; then
  git -C "${TMP_DIR}/repo" add catalog-info.yaml
  git -C "${TMP_DIR}/repo" commit -m "Add catalog-info.yaml for ${COMPONENT_NAME}" >/dev/null
  git -C "${TMP_DIR}/repo" push origin main >/dev/null
  echo "Pushed catalog-info.yaml to ${GITEA_URL}/${GITEA_USER}/${REPO_NAME}."
else
  echo "catalog-info.yaml is already up to date in ${REPO_NAME}."
fi

TARGET_URL="${GITEA_URL}/${GITEA_USER}/${REPO_NAME}/src/branch/main/catalog-info.yaml"
echo "Registering ${TARGET_URL} in Backstage..."

HTTP_STATUS="$(curl -s -o "${TMP_DIR}/resp.json" -w "%{http_code}" \
  -X POST "${BACKSTAGE_BACKEND}/api/catalog/locations" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${LAB_TOKEN}" \
  -d "{\"type\":\"url\",\"target\":\"${TARGET_URL}\"}")"

if [ "${HTTP_STATUS}" = "201" ] || [ "${HTTP_STATUS}" = "200" ]; then
  echo "Registered '${COMPONENT_NAME}' in the Backstage Software Catalog."
elif [ "${HTTP_STATUS}" = "409" ]; then
  echo "Location is already registered in Backstage (HTTP 409). Refreshing catalog..."
else
  echo "Error: Backstage returned HTTP ${HTTP_STATUS}:" >&2
  cat "${TMP_DIR}/resp.json" >&2
  echo "" >&2
  exit 1
fi

echo ""
echo "Open the component in your browser:"
echo "  ${BACKSTAGE_FRONTEND}/catalog/default/component/${COMPONENT_NAME}"
echo "Repository link:"
echo "  ${GITEA_URL}/${GITEA_USER}/${REPO_NAME}"
