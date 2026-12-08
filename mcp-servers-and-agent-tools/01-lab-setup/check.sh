#!/usr/bin/env bash
# Checks every piece of the lab and changes nothing, so run it whenever you like: ./check.sh
# (setup.sh runs it last). If you set up a different model, name it again: MODEL=<name> ./check.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$(dirname "$HERE")/.venv"
MODEL="${MODEL:-llama3.2:3b}"
KUBECTL=(kubectl --context kind-lab)

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

echo "== check 1/4: node ready"
"${KUBECTL[@]}" wait --for=condition=Ready nodes --all --timeout=120s \
  || fail "the node is not Ready (is Docker running? see: kubectl --context kind-lab get nodes)"

echo "== check 2/4: demo app and Prometheus running and scraping"
"${KUBECTL[@]}" -n shop rollout status deployment/checkout --timeout=180s \
  || fail "the checkout pods are not ready (see: kubectl --context kind-lab -n shop get pods)"
"${KUBECTL[@]}" -n monitoring rollout status deployment/prometheus --timeout=180s \
  || fail "the Prometheus pod is not ready (see: kubectl --context kind-lab -n monitoring get pods)"
python3 "$HERE/checks.py" prometheus || fail "Prometheus is not answering on http://localhost:9090"

echo "== check 3/4: MCP SDK in $VENV"
"$VENV/bin/python" -c 'import importlib.metadata as m; from mcp.server import MCPServer; print("mcp", m.version("mcp"), "imports fine")' \
  || fail "the MCP SDK is missing from $VENV: run ./setup.sh again"

echo "== check 4/4: local model answering"
python3 "$HERE/checks.py" model "$MODEL" || fail "the local model did not answer"

echo "All checks passed: node ready, Prometheus up, MCP SDK installed, $MODEL answered the test prompt."
