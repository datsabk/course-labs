#!/usr/bin/env bash
# Builds the incident lab on your laptop: a kind cluster running the shop app,
# Prometheus and Alertmanager, plus a small model in Ollama. Then it runs
# check.sh. Safe to run again: it reuses what already exists.
#
#   ./setup.sh                  # uses the default model, llama3.2:3b
#   MODEL=<name> ./setup.sh     # uses another Ollama model instead
set -euo pipefail
cd "$(dirname "$0")"

CLUSTER=incident-lab
CTX="kind-$CLUSTER"          # the kubectl context kind creates for this cluster
MODEL="${MODEL:-llama3.2:3b}"
CHART_VERSION=31.2.0         # prometheus-community/prometheus chart (Prometheus v3.17.0)
OLLAMA_URL=http://127.0.0.1:11434

fail() { echo "FAILED: $*" >&2; exit 1; }
stage() { echo; echo "== stage $1/6: $2"; }

stage 1 "check the tools"
for tool in docker kind kubectl helm ollama curl python3; do
  command -v "$tool" >/dev/null 2>&1 || fail "$tool is not installed: see ../README.md"
done
docker info >/dev/null 2>&1 \
  || fail "Docker is not running: start Docker Desktop (or the docker service), then run ./setup.sh again"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail "python3 is older than 3.10"
echo "found docker, kind, kubectl, helm, ollama, curl and python3; Docker is running"

stage 2 "create the kind cluster $CLUSTER"
clusters="$(kind get clusters 2>/dev/null || true)"
if grep -qx "$CLUSTER" <<<"$clusters"; then
  echo "cluster $CLUSTER already exists: reusing it"
else
  kind create cluster --name "$CLUSTER" --config kind-config.yaml --wait 120s
fi
# Every kubectl and helm command names the lab's context, so none can touch another cluster.
kubectl --context "$CTX" wait --for=condition=Ready node --all --timeout=120s

stage 3 "deploy the shop app"
kubectl --context "$CTX" apply -k shop/
for app in cart payment checkout loadgen; do
  kubectl --context "$CTX" -n shop rollout status "deployment/$app" --timeout=180s
done

stage 4 "install Prometheus and Alertmanager (chart prometheus $CHART_VERSION)"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
helm repo update prometheus-community >/dev/null
if helm status prometheus --namespace monitoring --kube-context "$CTX" >/dev/null 2>&1; then
  echo "release prometheus already installed: keeping it"
else
  helm install prometheus prometheus-community/prometheus --version "$CHART_VERSION" \
    --namespace monitoring --create-namespace --kube-context "$CTX" \
    --values monitoring-values.yaml >/dev/null
  echo "release prometheus installed in namespace monitoring"
fi
kubectl --context "$CTX" -n monitoring rollout status deployment/prometheus-server --timeout=300s
kubectl --context "$CTX" -n monitoring wait --for=condition=Ready pod --all --timeout=300s

stage 5 "pull the model $MODEL in Ollama"
curl -fsS "$OLLAMA_URL/api/version" >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: open the Ollama app or run 'ollama serve', then run ./setup.sh again"
models="$(ollama list | awk 'NR > 1 {print $1}')"
if grep -qxF "$MODEL" <<<"$models"; then
  echo "$MODEL is already pulled: no download needed"
else
  ollama pull "$MODEL"
fi

stage 6 "check the app, the monitoring and the model"
MODEL="$MODEL" bash check.sh
