#!/usr/bin/env bash
# Read-only health check for Ollama, promptfoo, and Langfuse. Run any time: ./check.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL_A="${MODEL_A:-llama3.2:1b}"
MODEL_B="${MODEL_B:-qwen2.5:1.5b}"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

echo "== check 1/4: tool versions"
for tool in docker node npm ollama promptfoo curl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (run ./setup.sh or see ../README.md)"
done
printf 'docker       %s\n' "$(docker version --format '{{.Server.Version}}' 2>/dev/null || fail 'Docker daemon is not running')"
printf 'compose      %s\n' "$(docker compose version --short 2>/dev/null)"
printf 'node         %s\n' "$(node --version)"
printf 'ollama       %s\n' "$(ollama --version)"
printf 'promptfoo    %s\n' "$(promptfoo --version)"

echo "== check 2/4: Ollama on 127.0.0.1:11434"
curl -fsS http://127.0.0.1:11434/api/version || fail "Ollama is not answering on 127.0.0.1:11434"
printf '\n'
models_out="$(ollama list)"
printf '%s\n' "$models_out" | grep -q "$MODEL_A" || fail "model $MODEL_A is not pulled (run ollama pull $MODEL_A)"
printf '%s\n' "$models_out" | grep -q "$MODEL_B" || fail "model $MODEL_B is not pulled (run ollama pull $MODEL_B)"

echo "== check 3/4: promptfoo against both local models"
(cd "$HERE" && OLLAMA_BASE_URL="http://127.0.0.1:11434" promptfoo eval --no-cache -c "$HERE/promptfooconfig.yaml") \
  || fail "promptfoo smoke eval failed: check Ollama and promptfooconfig.yaml"

echo "== check 4/4: Langfuse on 127.0.0.1:3000"
docker compose -f "$HERE/docker-compose.yml" ps
health_json="$(curl -fsS "http://127.0.0.1:3000/api/public/health?failIfDatabaseUnavailable=true")" \
  || fail "Langfuse health check failed on http://127.0.0.1:3000/api/public/health"
printf 'health: %s\n' "$health_json"
login_code="$(curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1:3000/auth/sign-in)"
[ "$login_code" = "200" ] || fail "Langfuse login page returned HTTP $login_code on http://127.0.0.1:3000/auth/sign-in"
printf 'login page: HTTP %s at http://127.0.0.1:3000/auth/sign-in\n' "$login_code"

echo "All checks passed: both models pulled, promptfoo verified, and Langfuse reachable on http://127.0.0.1:3000."
