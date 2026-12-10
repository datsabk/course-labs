#!/usr/bin/env bash
# Feeds the chart's check errors back to the course's agent, then runs the checks again. Run it here: ./fix.sh
#   1. runs the checks on chart/: helm lint, then helm template piped into a server-side dry run on kind-agent-lab
#   2. if one failed: makes a fresh work/ with AGENTS.md, the Makefile and a copy of chart/, and gives the agent
#      the brief (prompt.txt) and the error output as text
#   3. moves the agent's chart back to chart/ (the chart before is kept as chart.prev/) and shows the diff
#   4. runs the same checks again
# The agent still cannot reach the cluster: only this script runs the dry run, as you would by hand.
# Another model: MODEL=qwen2.5-coder:7b ./fix.sh   More steps: STEPS=20 ./fix.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT="$HERE/../01-lab-setup/agent.py"
STEPS="${STEPS:-15}"
CONTEXT=kind-agent-lab        # the lab cluster from 01-lab-setup, never your current context
cd "$HERE"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

[ -f "$AGENT" ] || fail "no agent at $AGENT: clone the whole course-labs repository and run 01-lab-setup/setup.sh"
for tool in python3 make helm kubectl curl diff; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
[ -f chart/Chart.yaml ] || fail "no chart/Chart.yaml: run ./generate.sh first, or copy the person's chart: cp -R reference chart"
kubectl --context "$CONTEXT" get --raw /readyz >/dev/null 2>&1 \
  || fail "the kind cluster agent-lab is not answering: run ../01-lab-setup/check.sh"
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: start it, then run ../01-lab-setup/check.sh"

# The checks, as you would type them, with their output. Returns 1 if any of them failed.
run_checks() {
  local rc=0
  echo "\$ helm lint chart"
  helm lint chart 2>&1 || rc=1
  echo "\$ helm template web chart | kubectl apply --dry-run=server -f -"
  { helm template web chart | kubectl --context "$CONTEXT" apply --dry-run=server -f - ; } 2>&1 || rc=1
  return "$rc"
}

echo "== 1/4 the checks on chart/"
if out="$(run_checks)"; then
  echo "$out"
  echo "All checks passed: there is no error to feed back. To practise, plant a mistake (see README.md)."
  exit 0
fi
echo "$out"

echo "== 2/4 the agent fixes chart/ from the errors (at most $STEPS steps)"
rm -rf work
mkdir work
cp AGENTS.md Makefile work/
cp -R chart work/chart
task="The Helm chart in chart/ fails the checks below. Fix chart/ so that they pass, following AGENTS.md.
Read each file before you change it. Change only what the errors point to, and keep every value from the brief.
Your check \"check\" runs helm lint and helm template only. It cannot reach the cluster, so an error that starts
with \"Error from server\" will not show up in it: read that error carefully and compare the chart with the brief.

The brief the chart was written from:
$(cat prompt.txt)

The check output:
$(printf '%s\n' "$out" | tail -c 3000)

Finish with every file you changed and why."
status=0
python3 "$AGENT" --dir "$HERE/work" --max-steps "$STEPS" "$task" || status=$?

echo "== 3/4 what the agent changed"
[ -f work/chart/Chart.yaml ] || fail "the agent left no work/chart/Chart.yaml (work/ is kept); chart/ is unchanged"
rm -rf chart.prev
mv chart chart.prev
mv work/chart chart
if diff -ru chart.prev chart; then
  echo "(no changes: the agent changed nothing in chart/)"
fi
[ "$status" -eq 0 ] || echo "warning: the agent stopped before it finished, so its change may be incomplete"

echo "== 4/4 the checks again"
if out="$(run_checks)"; then
  echo "$out"
  echo "PASS: all checks pass now. Read the diff above before you keep it; chart.prev/ holds the chart before."
  exit 0
fi
echo "$out"
echo "The checks still fail. Run ./fix.sh again to feed back the new errors, or fix chart/ yourself."
exit 1
