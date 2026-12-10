#!/usr/bin/env bash
# The bench for every lab of "AI Coding Agents for DevOps and SRE". Run it in this folder: ./setup.sh
#   1. checks that every tool is installed and Docker is running
#   2. creates the kind cluster "agent-lab" (or reuses it) and switches kubectl to it
#   3. pulls the small coding model with Ollama
#   4. makes work/, a fresh copy of practice/ for the agent to edit
#   then runs check.sh: tool versions, a Ready node, a one-line model reply and the agent's self-test.
# Safe to run again: it reuses what exists. Another model: MODEL=qwen2.5-coder:7b ./setup.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER=agent-lab
export MODEL="${MODEL:-qwen2.5-coder:3b}"

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

step "1/4 tools"
for tool in docker kind kubectl helm kubeconform ollama python3 make curl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
docker info >/dev/null 2>&1 || fail "Docker is installed but not running: start Docker Desktop or the Docker service"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
  || fail "the agent script needs Python 3.10 or newer, and python3 is $(python3 --version 2>&1)"
echo "found docker (running), kind, kubectl, helm, kubeconform, ollama, python3, make and curl"

step "2/4 kind cluster $CLUSTER"
if grep -qx "$CLUSTER" <<<"$(kind get clusters 2>/dev/null || true)"; then
  echo "cluster $CLUSTER exists: reusing it"
else
  kind create cluster --name "$CLUSTER" --config "$HERE/kind-config.yaml" --wait 120s \
    || fail "kind could not create the cluster: check docker info, give Docker more memory, then run ./setup.sh again"
fi
kubectl config use-context "kind-$CLUSTER"

step "3/4 local model $MODEL"
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: start the Ollama app, or run ollama serve in another terminal"
ollama pull "$MODEL" || fail "could not pull $MODEL: check your internet connection and the model name"

step "4/4 practice folder"
if [ -d "$HERE/work" ]; then
  echo "work/ exists: keeping it (./reset.sh makes a fresh copy)"
else
  cp -R "$HERE/practice" "$HERE/work"
  echo "work/ created: a fresh copy of practice/ for the agent to edit"
fi

printf '\n'
bash "$HERE/check.sh"
