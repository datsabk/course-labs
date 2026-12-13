#!/usr/bin/env bash
# Triages one app of the lab with the local model, in three steps:
#   1. collect  pod status, ReplicaSets, describe, events and logs, with read-only kubectl
#   2. bundle   bundle.py redacts, trims and labels them into one evidence bundle
#   3. ask      ask.py sends the bundle with prompts/triage.md to the model and prints its answer
#
#   ./triage.sh shop cart                # NAMESPACE APP: APP names the Deployment and its app= label
#   MODEL=<name> ./triage.sh shop cart   # another Ollama model (default llama3.2:3b)
#
# Everything goes to out/APP/: raw/ (what kubectl printed), bundle.txt, prompt.txt and
# answer.txt; each run replaces them. It never changes the cluster: every kubectl command
# is get, describe, events or logs, and the model's answer is only printed.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab            # every command names the lab's context, never your current one
MODEL="${MODEL:-llama3.2:3b}"

fail() { echo "FAILED: $*" >&2; exit 1; }

[ $# -eq 2 ] || { echo "usage: ./triage.sh NAMESPACE APP   (for example: ./triage.sh shop cart)" >&2; exit 2; }
NS="$1"
APP="$2"
name='^[a-z0-9]([-a-z0-9]*[a-z0-9])?$'   # Kubernetes names: also keeps out/APP inside this folder
[[ "$NS" =~ $name && "$APP" =~ $name ]] || fail "namespace and app must be Kubernetes names, such as: shop cart"
OUT="out/$APP"
RAW="$OUT/raw"
k() { kubectl --context "$CTX" -n "$NS" "$@"; }

k get deployment "$APP" >/dev/null 2>&1 \
  || fail "cannot find deployment/$APP in namespace $NS: is the lab running? Try ../01-lab-setup/check.sh"
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: open the Ollama app or run 'ollama serve'"

echo "== step 1/3: collect evidence for deployment/$APP in namespace $NS (read-only)"
rm -rf "$OUT"
mkdir -p "$RAW"
date -u +%Y-%m-%dT%H:%M:%SZ        > "$RAW/collected-at.txt"
k get pods                         > "$RAW/pods.txt"
k get replicasets -o json          > "$RAW/replicasets.json"
k describe pod -l "app=$APP"       > "$RAW/describe.txt"
pods="$(k get pods -l "app=$APP" -o jsonpath='{.items[*].metadata.name}')"
[ -n "$pods" ] || fail "no pod has the label app=$APP: put the app back with ../01-lab-setup/reset.sh"
for pod in $pods; do
  # 2>&1 keeps kubectl's own errors, such as "previous terminated container ... not found":
  # they are evidence too.
  k events --for "pod/$pod"                         > "$RAW/events-$pod.txt" 2>&1 || true
  k logs "$pod" --previous --timestamps --tail=200  > "$RAW/logs-previous-$pod.txt" 2>&1 || true
  k logs "$pod" --timestamps --tail=200             > "$RAW/logs-current-$pod.txt" 2>&1 || true
done
echo "collected: pod status, ReplicaSets, describe, and events and logs of: $pods"

echo "== step 2/3: redact, trim and label the evidence bundle"
python3 bundle.py "$NS" "$APP" "$OUT"

echo "== step 3/3: ask $MODEL with prompts/triage.md (a small model can take a minute)"
MODEL="$MODEL" python3 ask.py "$OUT"
