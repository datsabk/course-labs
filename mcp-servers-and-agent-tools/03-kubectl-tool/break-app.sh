#!/usr/bin/env bash
# Breaks the demo app on purpose, the way a bad release would. Run it in this folder: ./break-app.sh
# A typo turns the setting --port=9898 into --port=98980, which is not a valid port (the highest is 65535), so
# podinfo cannot start its web server and exits. Undo it with ./fix-app.sh.
# The Deployment rolls out one new pod with the bad setting and keeps the two old pods running: with 2 replicas,
# its rolling update may add 1 pod (25%, rounded up) and remove 0 (25%, rounded down) until the new pod is ready.
set -euo pipefail

KUBECTL=(kubectl --context kind-lab -n shop)   # you, as the cluster admin: the MCP server's account cannot do this
WAIT=120                                       # seconds to wait for the new pod to start crash-looping

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

# command[1] of the checkout container is --port=9898 in ../01-lab-setup/demo-app.yaml
"${KUBECTL[@]}" patch deployment checkout --type=json \
  -p '[{"op": "replace", "path": "/spec/template/spec/containers/0/command/1", "value": "--port=98980"}]' \
  || fail "could not change deployment checkout: run ../01-lab-setup/check.sh first"

echo "waiting up to $WAIT s for the new checkout pod to crash..."
for _ in $(seq 1 $((WAIT / 5))); do
  if "${KUBECTL[@]}" get pods -l app=checkout --no-headers 2>/dev/null | grep -q CrashLoopBackOff; then
    "${KUBECTL[@]}" get pods -l app=checkout
    echo "Broken: one checkout pod keeps crashing. Ask the agent: python agent.py \"Why is the checkout pod failing?\""
    exit 0
  fi
  sleep 5
done
"${KUBECTL[@]}" get pods -l app=checkout
fail "no checkout pod reached CrashLoopBackOff within $WAIT s: look at the pods above"
