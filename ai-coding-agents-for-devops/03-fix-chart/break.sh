#!/usr/bin/env bash
# Breaks the lab's chart in three ways, on purpose. Run it in this folder: ./break.sh  (again for a fresh start)
#   1. copies the working chart reference/ to chart/ (an older chart/, chart.prev/ and work/ are deleted)
#   2. makes three small edits to chart/templates/deployment.yaml, mistakes that AI-written charts really contain:
#        a bad selector  the Deployment selects pods by app: web, a label its own pods do not have
#        a missing port  the port named http loses its containerPort line
#        a wrong probe   the readiness probe asks for /ready, a path podinfo answers with 404
#   3. deletes the namespace fix-lab on the kind cluster, if it exists, so agent-fix.sh starts on an empty one
# Its output does not say what it broke: the checks' evidence does, in agent-fix.sh.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT=kind-agent-lab        # the lab cluster from 01-lab-setup, never your current context
NS=fix-lab                    # this lab's own namespace
cd "$HERE"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || fail "python3 is not installed (see ../README.md, What you need)"
[ -f reference/templates/deployment.yaml ] || fail "reference/ is missing: clone the whole course-labs repository"

echo "== 1/3 a fresh copy of the working chart"
rm -rf chart chart.prev work
cp -R reference chart
echo "chart/ is a copy of reference/"

echo "== 2/3 three mistakes in chart/"
python3 - chart/templates/deployment.yaml <<'PY'
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as f:
    text = f.read()
edits = [
    # a bad selector: two lines become one, with a label the pod template does not set
    ("    matchLabels:\n      app.kubernetes.io/name: {{ .Chart.Name }}\n"
     "      app.kubernetes.io/instance: {{ .Release.Name }}\n",
     "    matchLabels:\n      app: {{ .Release.Name }}\n"),
    # a missing port: the named port keeps its name but loses its number
    ("              containerPort: {{ .Values.containerPort }}\n", ""),
    # a wrong probe: /ready instead of /readyz
    ("              path: /readyz\n", "              path: /ready\n"),
]
for old, new in edits:
    if text.count(old) != 1:
        sys.exit("break.sh: chart/templates/deployment.yaml is not the copy of reference/ it expected")
    text = text.replace(old, new)
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
PY
echo "chart/ is now broken in three places"

echo "== 3/3 an empty namespace $NS"
if kubectl --context "$CONTEXT" get --raw /readyz >/dev/null 2>&1; then
  kubectl --context "$CONTEXT" delete namespace "$NS" --ignore-not-found
  echo "namespace $NS is gone; agent-fix.sh creates it again"
else
  echo "note: the kind cluster agent-lab is not answering, so $NS was not checked. Run ../01-lab-setup/check.sh"
fi
echo "Next: make validate shows the first symptom, and ./agent-fix.sh lets the agent fix them."
