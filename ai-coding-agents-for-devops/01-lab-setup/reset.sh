#!/usr/bin/env bash
# Puts the bench back to a clean state in one command: ./reset.sh
# Deletes the kind cluster agent-lab and the agent's work/ folder, then runs setup.sh again.
# The model stays downloaded, so a reset takes a minute or two, not a new download.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER=agent-lab

echo "== reset: delete cluster $CLUSTER and work/"
if grep -qx "$CLUSTER" <<<"$(kind get clusters 2>/dev/null || true)"; then
  kind delete cluster --name "$CLUSTER"
else
  echo "no cluster $CLUSTER: nothing to delete"
fi
rm -rf "$HERE/work"
echo "work/ deleted"

exec bash "$HERE/setup.sh"
