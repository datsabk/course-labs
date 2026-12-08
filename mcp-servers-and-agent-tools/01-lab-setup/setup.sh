#!/usr/bin/env bash
# One-time setup for the labs of "Building MCP Servers and Agent Tools". Run it in this folder: ./setup.sh
#   1. checks the tools you need             4. pulls a small local model with Ollama
#   2. creates the kind cluster "lab"        5. makes the Python virtual environment ../.venv with the MCP SDK
#   3. deploys the demo app and Prometheus   6. runs check.sh, which tests every piece
# Safe to run again: it reuses what already exists. Use another model with: MODEL=<name> ./setup.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$(dirname "$HERE")/.venv"               # shared by every lab folder: ../.venv from each of them
CLUSTER=lab
MODEL="${MODEL:-llama3.2:3b}"
KUBECTL=(kubectl --context "kind-$CLUSTER")    # every kubectl call names the lab cluster, never another one

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

step "1/6 tools"
for tool in docker kind kubectl ollama python3 curl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
docker info >/dev/null 2>&1 || fail "Docker is installed but not running: start Docker Desktop or the Docker service"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
  || fail "the MCP SDK needs Python 3.10 or newer, and python3 is $(python3 --version 2>&1)"
echo "found docker, kind, kubectl, ollama, curl and $(python3 --version 2>&1)"
case "$(kind --version 2>&1)" in
  *0.33.*) ;;
  *) echo "warning: this lab was written for kind v0.33.0 (its node image is pinned for that release); you have: $(kind --version 2>&1)" ;;
esac

step "2/6 kind cluster $CLUSTER"
clusters="$(kind get clusters 2>/dev/null || true)"
if grep -qx "$CLUSTER" <<<"$clusters"; then
  echo "cluster $CLUSTER exists: reusing it"
  docker port "$CLUSTER-control-plane" 30090/tcp >/dev/null 2>&1 \
    || fail "cluster $CLUSTER has no Prometheus port, so another lab made it. Delete it with: kind delete cluster --name $CLUSTER, then run ./setup.sh again"
else
  python3 "$HERE/checks.py" port-free 9090 \
    || fail "port 9090 is taken (another Prometheus?). Stop that program, then run ./setup.sh again"
  kind create cluster --name "$CLUSTER" --config "$HERE/kind-config.yaml" --wait 120s \
    || fail "kind could not create the cluster: check docker info, give Docker more memory, then run ./setup.sh again"
fi
kubectl config use-context "kind-$CLUSTER"
"${KUBECTL[@]}" wait --for=condition=Ready nodes --all --timeout=120s \
  || fail "the node did not become Ready: run kubectl --context kind-lab get nodes to see why"

step "3/6 demo app and Prometheus"
"${KUBECTL[@]}" apply -f "$HERE/demo-app.yaml" -f "$HERE/prometheus.yaml" \
  || fail "kubectl could not apply the manifests (see the error above)"
"${KUBECTL[@]}" -n shop rollout status deployment/checkout --timeout=300s \
  || fail "the checkout pods did not start: run kubectl --context kind-lab -n shop get pods"
"${KUBECTL[@]}" -n monitoring rollout status deployment/prometheus --timeout=300s \
  || fail "Prometheus did not start: run kubectl --context kind-lab -n monitoring get pods"

step "4/6 local model $MODEL"
curl -fsS http://localhost:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: start the Ollama app, or run ollama serve in another terminal"
ollama pull "$MODEL" || fail "could not pull $MODEL: check your internet connection and the model name"

step "5/6 Python virtual environment $VENV"
if ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then   # missing, or left half-made by a failed try
  python3 -m venv --clear "$VENV" || fail "could not create $VENV (on Debian or Ubuntu, install the python3-venv package)"
fi
"$VENV/bin/python" -m pip install --disable-pip-version-check -r "$HERE/requirements.txt" \
  || fail "pip could not install the MCP SDK: check your internet connection, then run ./setup.sh again"

step "6/6 checks"
MODEL="$MODEL" bash "$HERE/check.sh"
