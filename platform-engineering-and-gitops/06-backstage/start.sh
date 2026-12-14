#!/usr/bin/env bash
set -euo pipefail

# Pinned @backstage/create-app version (matches Backstage v1.57.x release line)
CREATE_APP_VERSION="0.9.4"
APP_DIR="app"
FRONTEND_PORT="3001"
BACKEND_PORT="7007"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "${SCRIPT_DIR}"

if ! command -v node >/dev/null 2>&1; then
  echo "Error: node is required (Node.js 24 ^24.15.0 or Node.js 26 ^26.13.0)." >&2
  exit 1
fi

NODE_MAJOR="$(node -p "process.versions.node.split('.')[0]")"
if [ "${NODE_MAJOR}" -lt 24 ]; then
  echo "Error: Backstage v1.57+ requires Node.js 24 or 26 (found $(node -v))." >&2
  exit 1
fi

if ! command -v yarn >/dev/null 2>&1; then
  if command -v corepack >/dev/null 2>&1; then
    echo "Yarn not found; enabling Corepack..."
    corepack enable
  fi
  if ! command -v yarn >/dev/null 2>&1; then
    echo "Error: yarn is required. Node.js 25+ no longer bundles Corepack." >&2
    echo "Install and enable it with: npm install -g corepack && corepack enable" >&2
    exit 1
  fi
fi

if [ ! -d "${APP_DIR}" ]; then
  echo "Scaffolding Backstage app with @backstage/create-app@${CREATE_APP_VERSION}..."
  echo "This downloads dependencies and may take a few minutes on the first run."
  printf "%s\n" "${APP_DIR}" | npx --yes "@backstage/create-app@${CREATE_APP_VERSION}"
fi

cp "${SCRIPT_DIR}/app-config.local.yaml" "${SCRIPT_DIR}/${APP_DIR}/app-config.local.yaml"

if [ -f "${SCRIPT_DIR}/backstage.pid" ]; then
  OLD_PID="$(cat "${SCRIPT_DIR}/backstage.pid")"
  if kill -0 "${OLD_PID}" 2>/dev/null; then
    echo "Backstage is already running (PID ${OLD_PID}) on http://127.0.0.1:${FRONTEND_PORT}"
    exit 0
  fi
  rm -f "${SCRIPT_DIR}/backstage.pid"
fi

echo "Starting Backstage (frontend: http://127.0.0.1:${FRONTEND_PORT}, backend: http://127.0.0.1:${BACKEND_PORT})..."
cd "${SCRIPT_DIR}/${APP_DIR}"
PORT="${FRONTEND_PORT}" HOST="127.0.0.1" nohup yarn start > "${SCRIPT_DIR}/backstage.log" 2>&1 &
BACKSTAGE_PID=$!
echo "${BACKSTAGE_PID}" > "${SCRIPT_DIR}/backstage.pid"

echo "Waiting for Backstage backend on port ${BACKEND_PORT}..."
for i in $(seq 1 60); do
  if curl -sf "http://127.0.0.1:${BACKEND_PORT}/.backstage/health/v1/readiness" >/dev/null 2>&1; then
    echo "Backstage is ready."
    echo "  Frontend: http://127.0.0.1:${FRONTEND_PORT}"
    echo "  Backend:  http://127.0.0.1:${BACKEND_PORT}"
    echo "  Log file: ${SCRIPT_DIR}/backstage.log"
    exit 0
  fi
  if ! kill -0 "${BACKSTAGE_PID}" 2>/dev/null; then
    echo "Error: Backstage exited early. Check ${SCRIPT_DIR}/backstage.log" >&2
    exit 1
  fi
  sleep 2
done

echo "Backstage is still starting up. Check progress with: tail -f ${SCRIPT_DIR}/backstage.log"
