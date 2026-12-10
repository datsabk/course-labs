#!/usr/bin/env bash
# Checks every piece of the bench and changes nothing, so run it whenever you like: ./check.sh
# (setup.sh runs it last). If you set up another model, name it again: MODEL=<name> ./check.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT=kind-agent-lab
export MODEL="${MODEL:-qwen2.5-coder:3b}"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }
warn() { printf '  warning: %s\n' "$*"; }

echo "== check 1/4: tool versions"
for tool in docker kind kubectl helm kubeconform python3 make; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
docker_v="$(docker version --format '{{.Server.Version}}' 2>/dev/null)" \
  || fail "Docker is not running: start Docker Desktop or the Docker service"
read -r _ kind_v _ <<<"$(kind version)"                  # "kind v0.33.0 go… os/arch": keep the 2nd word
kubectl_v="$(kubectl version --client 2>/dev/null)"      # "Client Version: v1.37.0", then a Kustomize line
kubectl_v="${kubectl_v%%$'\n'*}"
kubectl_v="${kubectl_v#Client Version: }"
helm_v="$(helm version --template '{{.Version}}')"
kubeconform_v="$(kubeconform -v)"
printf '%-12s %s\n' docker "$docker_v" kind "$kind_v" kubectl "$kubectl_v" helm "$helm_v" kubeconform "$kubeconform_v"
case "$kind_v" in v0.33.*) ;; *) warn "written for kind v0.33.0, whose node image kind-config.yaml pins" ;; esac
case "$kubectl_v" in v1.36.*|v1.37.*|v1.38.*) ;; *) warn "use kubectl 1.36 to 1.38 with the cluster's Kubernetes v1.37.0" ;; esac
case "$helm_v" in v4.*) ;; *) warn "written for Helm 4; Helm 3.8 or newer works, with slightly different output" ;; esac

echo "== check 2/4: kind node"
kubectl --context "$CONTEXT" wait --for=condition=Ready node --all --timeout=120s >/dev/null 2>&1 \
  || fail "the node of agent-lab is not Ready: start Docker, then run ./setup.sh (it reuses the cluster)"
kubectl --context "$CONTEXT" get nodes

echo "== check 3/4: local model"
python3 "$HERE/agent.py" --ping || fail "the local model did not answer (see the lines above)"

echo "== check 4/4: agent script"
python3 "$HERE/agent.py" --self-test || fail "the agent script's walls did not hold (see the lines above)"

echo "All checks passed. Reset the lab any time with ./reset.sh"
