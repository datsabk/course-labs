#!/usr/bin/env bash
# Lets the course's agent draft a Helm chart for the web app. Run it in this folder: ./generate.sh
#   1. makes work/, a scratch folder holding only AGENTS.md (the rules) and the Makefile (the checks)
#   2. runs ../01-lab-setup/agent.py in work/ with the task in prompt.txt; the agent writes work/chart/
#   3. moves the draft to chart/ (an older chart/ is kept as chart.prev/) and lists its files
# The agent never sees this script, the README or reference/, and it cannot reach the cluster.
# Another model: MODEL=qwen2.5-coder:7b ./generate.sh   More steps: STEPS=30 ./generate.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT="$HERE/../01-lab-setup/agent.py"
STEPS="${STEPS:-20}"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

[ -f "$AGENT" ] || fail "no agent at $AGENT: clone the whole course-labs repository and run 01-lab-setup/setup.sh"
for tool in python3 make helm curl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: start it, then run ../01-lab-setup/check.sh"

echo "== 1/3 scratch folder work/ with AGENTS.md and the Makefile"
rm -rf "$HERE/work"
mkdir "$HERE/work"
cp "$HERE/AGENTS.md" "$HERE/Makefile" "$HERE/work/"

echo "== 2/3 the agent drafts the chart (at most $STEPS steps)"
status=0
python3 "$AGENT" --dir "$HERE/work" --max-steps "$STEPS" "$(cat "$HERE/prompt.txt")" || status=$?

echo "== 3/3 hand the draft over"
extra="$(cd "$HERE/work" && find . -type f ! -path './chart/*' ! -name AGENTS.md ! -name Makefile)"
if [ -n "$extra" ]; then
  echo "note: the agent also wrote files outside chart/; they stay in work/ and are not used:"
  echo "$extra"
fi
[ -f "$HERE/work/chart/Chart.yaml" ] \
  || fail "the agent wrote no chart/Chart.yaml (work/ is kept): run ./generate.sh again, or see README.md"
if [ -d "$HERE/chart" ]; then
  rm -rf "$HERE/chart.prev"
  mv "$HERE/chart" "$HERE/chart.prev"
  echo "previous chart/ kept as chart.prev/"
fi
mv "$HERE/work/chart" "$HERE/chart"
echo "chart/ now holds the agent's draft:"
(cd "$HERE" && find chart -type f | sort)
if [ "$status" -eq 0 ]; then
  echo "The agent finished. Read every file, then install it: helm install web ./chart"
else
  echo "warning: the agent stopped before it finished, so the draft may be incomplete. Read it and run make check"
fi
