#!/usr/bin/env bash
set -euo pipefail

# Installs the Python Service Template into the local Gitea server
# and enables publish:gitea in the 06-backstage portal.

GITEA_URL="http://127.0.0.1:3000"
GITEA_USER="labadmin"
GITEA_PASS="labpass123"
GITEA_EMAIL="labadmin@example.com"
GITEA_ORG="lab-services"
TEMPLATE_REPO="platform-templates"
BACKSTAGE_BACKEND="http://127.0.0.1:7007"
BACKSTAGE_FRONTEND="http://127.0.0.1:3001"
LAB_TOKEN="lab-local-catalog-token"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKSTAGE_DIR="${SCRIPT_DIR}/../06-backstage"
APP_DIR="${BACKSTAGE_DIR}/app"

for cmd in git curl python3; do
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

if [ ! -d "${APP_DIR}" ]; then
  echo "Error: ${APP_DIR} not found." >&2
  echo "Start Backstage first from ../06-backstage with: ./start.sh" >&2
  exit 1
fi

if ! curl -sf "${BACKSTAGE_BACKEND}/.backstage/health/v1/readiness" >/dev/null 2>&1; then
  echo "Error: Backstage backend is not reachable at ${BACKSTAGE_BACKEND}." >&2
  echo "Start it from ../06-backstage with: ./start.sh" >&2
  exit 1
fi

echo "1/4 Creating '${GITEA_ORG}' org and '${TEMPLATE_REPO}' repo in Gitea (if needed)..."
ORG_STATUS="$(curl -s -o /dev/null -w "%{http_code}" \
  -u "${GITEA_USER}:${GITEA_PASS}" \
  "${GITEA_URL}/api/v1/orgs/${GITEA_ORG}")"

if [ "${ORG_STATUS}" = "404" ]; then
  curl -sf -u "${GITEA_USER}:${GITEA_PASS}" \
    -X POST "${GITEA_URL}/api/v1/orgs" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"${GITEA_ORG}\",\"visibility\":\"public\",\"description\":\"Services created from the Python Service Template\"}" >/dev/null
  echo "Created organization ${GITEA_URL}/${GITEA_ORG}."
else
  echo "Organization '${GITEA_ORG}' already exists."
fi

REPO_STATUS="$(curl -s -o /dev/null -w "%{http_code}" \
  -u "${GITEA_USER}:${GITEA_PASS}" \
  "${GITEA_URL}/api/v1/repos/${GITEA_USER}/${TEMPLATE_REPO}")"

if [ "${REPO_STATUS}" = "404" ]; then
  curl -sf -u "${GITEA_USER}:${GITEA_PASS}" \
    -X POST "${GITEA_URL}/api/v1/user/repos" \
    -H "Content-Type: application/json" \
    -d "{\"name\":\"${TEMPLATE_REPO}\",\"private\":false,\"auto_init\":false}" >/dev/null
  echo "Created ${GITEA_URL}/${GITEA_USER}/${TEMPLATE_REPO}."
else
  echo "Repository ${TEMPLATE_REPO} already exists."
fi

echo "2/4 Pushing template.yaml and skeleton/ to Gitea..."
TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

cp "${SCRIPT_DIR}/template.yaml" "${TMP_DIR}/template.yaml"
cp -R "${SCRIPT_DIR}/skeleton" "${TMP_DIR}/skeleton"

git -C "${TMP_DIR}" init -b main >/dev/null 2>&1
git -C "${TMP_DIR}" config user.name "Lab Admin"
git -C "${TMP_DIR}" config user.email "${GITEA_EMAIL}"
git -C "${TMP_DIR}" add template.yaml skeleton
git -C "${TMP_DIR}" commit -m "Add python-service-template and skeleton" >/dev/null
git -C "${TMP_DIR}" remote add origin "http://${GITEA_USER}:${GITEA_PASS}@127.0.0.1:3000/${GITEA_USER}/${TEMPLATE_REPO}.git"
git -C "${TMP_DIR}" push -u origin main --force >/dev/null 2>&1
echo "Pushed template files to ${GITEA_URL}/${GITEA_USER}/${TEMPLATE_REPO}."

echo "3/4 Enabling publish:gitea and Template entities in Backstage..."
BACKEND_PKG="${APP_DIR}/packages/backend/package.json"
BACKEND_INDEX="${APP_DIR}/packages/backend/src/index.ts"

NEEDS_RESTART=0
if ! grep -q "@backstage/plugin-scaffolder-backend-module-gitea" "${BACKEND_PKG}"; then
  echo "Installing @backstage/plugin-scaffolder-backend-module-gitea..."
  yarn --cwd "${APP_DIR}/packages/backend" add @backstage/plugin-scaffolder-backend-module-gitea
  NEEDS_RESTART=1
fi

if ! grep -q "plugin-scaffolder-backend-module-gitea" "${BACKEND_INDEX}"; then
  python3 - "${BACKEND_INDEX}" <<'PY'
import sys
path = sys.argv[1]
text = open(path, "r", encoding="utf-8").read()
line = "backend.add(import('@backstage/plugin-scaffolder-backend-module-gitea'));\n"
marker = "backend.start();"
if marker not in text:
    raise SystemExit("Could not find backend.start() in packages/backend/src/index.ts")
text = text.replace(marker, line + marker, 1)
open(path, "w", encoding="utf-8").write(text)
PY
  echo "Registered Gitea scaffolder module in packages/backend/src/index.ts."
  NEEDS_RESTART=1
fi

LOCAL_CFG="${BACKSTAGE_DIR}/app-config.local.yaml"
if ! grep -q "Template" "${LOCAL_CFG}" || ! grep -q "username: labadmin" "${LOCAL_CFG}"; then
  python3 - "${LOCAL_CFG}" <<'PY'
import sys
path = sys.argv[1]
text = open(path, "r", encoding="utf-8").read()
if "username: labadmin" not in text:
    old = "    - host: 127.0.0.1:3000\n      baseUrl: http://127.0.0.1:3000\n"
    new = (
        "    - host: 127.0.0.1:3000\n"
        "      baseUrl: http://127.0.0.1:3000\n"
        "      # Local-only dummy credentials for publish:gitea in this laptop lab.\n"
        "      username: labadmin\n"
        "      password: labpass123\n"
    )
    if old in text:
        text = text.replace(old, new, 1)
if "Template" not in text:
    text = text.replace(
        "[Component, System, API, Resource, Location, Group]",
        "[Component, System, API, Resource, Location, Group, Template]",
        1,
    )
open(path, "w", encoding="utf-8").write(text)
PY
  cp "${LOCAL_CFG}" "${APP_DIR}/app-config.local.yaml"
  echo "Updated app-config.local.yaml with Gitea credentials and Template kind."
  NEEDS_RESTART=1
fi

if [ "${NEEDS_RESTART}" = "1" ]; then
  echo "Restarting Backstage so new module and config load..."
  "${BACKSTAGE_DIR}/stop.sh"
  "${BACKSTAGE_DIR}/start.sh"
fi

echo "4/4 Registering template.yaml in the Backstage Software Catalog..."
TEMPLATE_URL="${GITEA_URL}/${GITEA_USER}/${TEMPLATE_REPO}/src/branch/main/template.yaml"
HTTP_STATUS="$(curl -s -o "${TMP_DIR}/resp.json" -w "%{http_code}" \
  -X POST "${BACKSTAGE_BACKEND}/api/catalog/locations" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${LAB_TOKEN}" \
  -d "{\"type\":\"url\",\"target\":\"${TEMPLATE_URL}\"}")"

if [ "${HTTP_STATUS}" = "201" ] || [ "${HTTP_STATUS}" = "200" ]; then
  echo "Registered 'python-service-template' in Backstage."
elif [ "${HTTP_STATUS}" = "409" ]; then
  echo "Template location is already registered in Backstage (HTTP 409)."
else
  echo "Error: Backstage returned HTTP ${HTTP_STATUS}:" >&2
  cat "${TMP_DIR}/resp.json" >&2
  echo "" >&2
  exit 1
fi

echo ""
echo "Done. Open the Create page in your browser:"
echo "  ${BACKSTAGE_FRONTEND}/create"
echo "Template repo in Gitea:"
echo "  ${GITEA_URL}/${GITEA_USER}/${TEMPLATE_REPO}"
echo "Target Gitea org for new services:"
echo "  ${GITEA_URL}/${GITEA_ORG}"
