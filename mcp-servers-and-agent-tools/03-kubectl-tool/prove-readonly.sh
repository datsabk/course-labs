#!/usr/bin/env bash
# Proves the MCP server's access is read-only where it counts: in the API server, not just in server.py.
# It leaves server.py out completely and runs plain kubectl with the server's own kubeconfig, the way an attacker
# would if a bug or a tricked model let them run any command as the server. Run it in this folder:
#   make prove-readonly      (or ./prove-readonly.sh)
# It tries one real delete. If RBAC were wrong and the delete worked, the Deployment would replace the pod.
set -euo pipefail

export KUBECONFIG="${MCP_KUBECONFIG:-$HOME/.kube/lab-mcp-reader.yaml}"   # the server's file, not your admin one
READER=(kubectl --context lab-mcp-reader -n shop)

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

[[ -f "$KUBECONFIG" ]] || fail "no read-only kubeconfig at $KUBECONFIG: run make setup first"

echo "== 1/2 as mcp-reader, read: list the checkout pods"
names="$("${READER[@]}" get pods -l app=checkout -o jsonpath='{.items[*].metadata.name}')" \
  || fail "mcp-reader could not list pods: run make setup again (its token lasts 4 hours)"
pod="${names%% *}"                                   # the first name in the list
[[ -n "$pod" ]] || fail "no checkout pods in shop: run ./fix-app.sh"
echo "allowed: mcp-reader can list pods, for example $pod"

echo "== 2/2 as mcp-reader, write: delete that pod"
echo "\$ kubectl --context lab-mcp-reader -n shop delete pod $pod --wait=false"
if out="$("${READER[@]}" delete pod "$pod" --wait=false 2>&1)"; then
  echo "$out"
  fail "the delete WORKED, so this account can write: check rbac.yaml and every binding that names mcp-reader"
fi
echo "$out"
[[ "$out" == *"(Forbidden)"* ]] || fail "the delete failed, but not because of RBAC (see the message above)"
echo "PASSED: the API server refused the delete. This account cannot write, whatever server.py's code does."
