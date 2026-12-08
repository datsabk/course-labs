#!/usr/bin/env bash
# Gives the MCP server its own read-only identity on the lab cluster. Run it in this folder: ./setup.sh (or make setup)
#   1. applies rbac.yaml as you, the cluster admin: namespace mcp, service account mcp-reader, ClusterRole
#      mcp-pod-reader and a RoleBinding for it in shop and in monitoring
#   2. asks the API server what mcp-reader may do (kubectl auth can-i --as) and stops if it may do too much
#   3. asks for a short-lived token for mcp-reader and writes a kubeconfig that holds only that token
# Safe to run again: it updates the objects and writes a fresh token. The token lasts 4 hours; run it again after.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADMIN=(kubectl --context kind-lab)                     # you, with kind's admin kubeconfig
SA="system:serviceaccount:mcp:mcp-reader"              # how the API server names the service account
OUT="${MCP_KUBECONFIG:-$HOME/.kube/lab-mcp-reader.yaml}"   # outside the repo, never committed
DURATION="${TOKEN_DURATION:-4h}"
CONTEXT=lab-mcp-reader                                 # the only context in that file; server.py names it

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

step "1/3 read-only account mcp-reader"
"${ADMIN[@]}" get namespace shop monitoring >/dev/null \
  || fail "the lab cluster is not ready: run ../01-lab-setup/check.sh first"
"${ADMIN[@]}" apply -f "$HERE/rbac.yaml" || fail "kubectl could not apply rbac.yaml (see the error above)"

step "2/3 what the API server lets mcp-reader do"
check() {   # check EXPECTED ARGS...: ask the API server whether mcp-reader may do ARGS, and compare
  local expected="$1" got
  shift
  got="$("${ADMIN[@]}" auth can-i "$@" --as="$SA" 2>/dev/null || true)"   # can-i exits 1 when it prints no
  printf '%-4s %s\n' "${got:-?}" "$*"
  [[ "$got" == "$expected"* ]] || fail "mcp-reader should get '$expected' for: $* (look for another binding)"
}
check yes list pods -n shop
check yes get pods --subresource=log -n shop
check yes list events -n monitoring
check no delete pods -n shop
check no get secrets -n shop
check no list pods -n kube-system

step "3/3 token and kubeconfig"
token="$("${ADMIN[@]}" -n mcp create token mcp-reader --duration="$DURATION")" \
  || fail "kubectl could not create a token for mcp-reader"
echo "token for mcp-reader, asked for $DURATION (the API server may choose another lifetime)"
# The API server's address and certificate authority come from kind's entry for the cluster in your kubeconfig.
server="$(kubectl config view --raw -o jsonpath='{.clusters[?(@.name=="kind-lab")].cluster.server}')"
ca="$(kubectl config view --raw -o jsonpath='{.clusters[?(@.name=="kind-lab")].cluster.certificate-authority-data}')"
[[ -n "$server" && -n "$ca" ]] || fail "no cluster kind-lab in your kubeconfig: run ../01-lab-setup/setup.sh"
mkdir -p "$(dirname "$OUT")"
umask 077                                              # only you may read the file: it holds a token
cat >"$OUT" <<EOF
# Written by setup.sh in course-labs/mcp-servers-and-agent-tools/03-kubectl-tool. It holds a short-lived token
# for the service account mcp-reader, which may only read pods, pod logs and events in shop and monitoring.
# Never commit it. Run make setup again for a new token.
apiVersion: v1
kind: Config
clusters:
  - name: kind-lab
    cluster:
      server: $server
      certificate-authority-data: $ca
users:
  - name: mcp-reader
    user:
      token: $token
contexts:
  - name: $CONTEXT
    context:
      cluster: kind-lab
      user: mcp-reader
      namespace: shop
current-context: $CONTEXT
EOF
chmod 600 "$OUT"
echo "wrote $OUT (context $CONTEXT)"

pods="$(KUBECONFIG="$OUT" kubectl --context "$CONTEXT" -n shop get pods -o name)" \
  || fail "the new kubeconfig does not work (see the error above)"
count="$(grep -c . <<<"$pods" || true)"
echo "the read-only kubeconfig works: as $SA it lists $count pods in shop"
echo "Ready. Next: ./break-app.sh, then python agent.py \"Why is the checkout pod failing?\""
