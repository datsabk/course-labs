#!/usr/bin/env bash
# Sets up the local LLMOps lab: Ollama with two small models, promptfoo, and self-hosted Langfuse.
# Safe to run again: it reuses pulled models, an existing .env, and running containers.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROMPTFOO_VERSION="${PROMPTFOO_VERSION:-0.127.0}"
MODEL_A="${MODEL_A:-llama3.2:1b}"
MODEL_B="${MODEL_B:-qwen2.5:1.5b}"

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

step "1/5 tools"
for tool in docker node npm ollama curl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
docker info >/dev/null 2>&1 \
  || fail "Docker is installed but not running: start Docker Desktop or the Docker service"
docker compose version >/dev/null 2>&1 \
  || fail "Docker Compose v2 is required (docker compose version failed)"
node -e 'const [maj,min]=process.versions.node.split(".").map(Number); if (maj < 22 || (maj === 22 && min < 22)) process.exit(1)' \
  || echo "  warning: promptfoo ${PROMPTFOO_VERSION} expects Node.js 22.22.2+, 24.15.0+, or 26+ (found $(node --version))"
echo "found docker (running), docker compose, node $(node --version), npm $(npm --version), ollama, and curl"

step "2/5 local models ($MODEL_A and $MODEL_B)"
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on 127.0.0.1:11434: start the Ollama app, or run ollama serve in another terminal"
ollama pull "$MODEL_A" || fail "could not pull $MODEL_A: check your internet connection and the model name"
ollama pull "$MODEL_B" || fail "could not pull $MODEL_B: check your internet connection and the model name"

step "3/5 promptfoo ($PROMPTFOO_VERSION)"
if command -v promptfoo >/dev/null 2>&1 && [ "$(promptfoo --version 2>/dev/null || true)" = "$PROMPTFOO_VERSION" ]; then
  echo "promptfoo $PROMPTFOO_VERSION already installed"
else
  npm install -g "promptfoo@${PROMPTFOO_VERSION}" \
    || fail "could not install promptfoo@${PROMPTFOO_VERSION}; check npm permissions or Node.js version"
fi
printf 'promptfoo version: %s\n' "$(promptfoo --version)"

step "4/5 Langfuse (Docker Compose on 127.0.0.1:3000)"
if [ ! -f "$HERE/.env" ]; then
  cp "$HERE/.env.example" "$HERE/.env"
  echo "created .env from .env.example (dummy local credentials)"
else
  echo ".env exists: keeping it"
fi
docker compose -f "$HERE/docker-compose.yml" --env-file "$HERE/.env" up -d \
  || fail "docker compose up failed: check Docker memory (at least 6 GB recommended)"

echo "waiting for Langfuse on http://127.0.0.1:3000/api/public/health (first start runs DB migrations)..."
ready=0
for _ in $(seq 1 36); do
  if curl -fsS "http://127.0.0.1:3000/api/public/health?failIfDatabaseUnavailable=true" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 5
done
[ "$ready" -eq 1 ] || fail "Langfuse did not become healthy in 180s: run docker compose logs langfuse-web"

step "5/5 verify"
bash "$HERE/check.sh"
