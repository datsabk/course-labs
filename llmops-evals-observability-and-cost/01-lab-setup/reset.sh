#!/usr/bin/env bash
# Resets Langfuse containers/volumes and promptfoo's response cache, then runs setup.sh again.
# Keeps pulled Ollama models so you do not re-download ~2.3 GB.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "== reset: stopping Langfuse, deleting volumes, and clearing promptfoo cache"
docker compose -f "$HERE/docker-compose.yml" down -v
if command -v promptfoo >/dev/null 2>&1; then
  promptfoo cache clear
fi
echo "deleted Langfuse volumes and cleared promptfoo cache (kept Ollama models)"

exec bash "$HERE/setup.sh"
