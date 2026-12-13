#!/usr/bin/env bash
# Drafts the incident's timeline and postmortem with the local model, in four steps:
#   1. collect   collect.py puts the alerts, AI summaries, your notes and the shop's
#                Kubernetes events into one event list, oldest first, one ID per event:
#                out/events.txt
#   2. timeline  draft.py asks the model for timeline.md (prompts/timeline.md)
#   3. draft     draft.py asks for postmortem.md (prompts/postmortem.md and template.md)
#   4. flag      review.py lists the lines to review: times and numbers the event list
#                does not hold, and words that blame a person
#
#   ./draft.sh              # the newest incident in ../04-alerts/summaries.log
#   ./draft.sh --sample     # the sample incident in sample/: no cluster needed
#   MODEL=<name> ./draft.sh
#
# It never changes the cluster: its only kubectl command is get events. The drafts
# stay in this folder for you to review.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab            # every command names the lab's context, never your current one
MODEL="${MODEL:-llama3.2:3b}"

fail() { echo "FAILED: $*" >&2; exit 1; }
usage() { echo "usage: ./draft.sh [--sample]" >&2; exit 2; }

[ $# -le 1 ] || usage
case "${1:-}" in
  "")       sample=no ;;
  --sample) sample=yes ;;
  *)        usage ;;
esac

curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: open the Ollama app or run 'ollama serve'"
mkdir -p out

echo "== step 1/4: collect alerts, summaries, commands and notes into one event list"
if [ "$sample" = yes ]; then
  python3 collect.py --sample
else
  # The API server keeps events for one hour by default: draft soon after the incident.
  if kubectl --context "$CTX" -n shop get events -o json > out/k8s-events.json 2>/dev/null; then
    echo "saved the Kubernetes events of namespace shop (the last hour) to out/k8s-events.json"
  else
    rm -f out/k8s-events.json
    echo "no Kubernetes events: the cluster did not answer, so the list holds none"
  fi
  python3 collect.py
fi

echo "== step 2/4: ask $MODEL for the timeline (a small model can take a minute)"
MODEL="$MODEL" python3 draft.py timeline
echo "== step 3/4: ask $MODEL for the postmortem draft, from template.md"
MODEL="$MODEL" python3 draft.py postmortem
echo "== step 4/4: flag lines to review"
python3 review.py
echo "Review timeline.md and postmortem.md against out/events.txt: accuracy first, then blame."
