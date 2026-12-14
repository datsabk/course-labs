#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOAD_TEST="$SCRIPT_DIR/../04-load-test/load-test.sh"

if [ ! -f "$LOAD_TEST" ]; then
  echo "ERROR: Expected load test script at $LOAD_TEST" >&2
  exit 1
fi

exec "$LOAD_TEST" "$@"
