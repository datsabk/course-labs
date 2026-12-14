#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="${SCRIPT_DIR}/backstage.pid"

if [ ! -f "${PID_FILE}" ]; then
  echo "No backstage.pid file found. Nothing to stop."
  exit 0
fi

PID="$(cat "${PID_FILE}")"
if kill -0 "${PID}" 2>/dev/null; then
  echo "Stopping Backstage (PID ${PID})..."
  kill "${PID}" 2>/dev/null || true
  sleep 2
  if kill -0 "${PID}" 2>/dev/null; then
    kill -9 "${PID}" 2>/dev/null || true
  fi
else
  echo "Process ${PID} is not running."
fi

rm -f "${PID_FILE}"
echo "Backstage stopped."
