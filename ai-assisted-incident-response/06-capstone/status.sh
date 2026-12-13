#!/usr/bin/env bash
# Status updates for people outside the incident, such as support staff and managers.
#
#   ./status.sh --draft     # the local model drafts an update (status.py); nothing is posted
#   ./status.sh "text"      # posts your update: appends it to status.txt, stamped with the
#                           # time now in UTC, and notes it in ../05-postmortem/notes.txt
#   MODEL=<name> ./status.sh --draft
#
# status.txt stands in for a status page or an incident channel: the lab stays local.
# Quote the text, so the shell leaves characters such as | > ; & ( ) alone.
set -euo pipefail
cd "$(dirname "$0")"

MODEL="${MODEL:-llama3.2:3b}"

fail() { echo "FAILED: $*" >&2; exit 1; }
usage() { echo 'usage: ./status.sh --draft   or   ./status.sh "your update"' >&2; exit 2; }

[ $# -gt 0 ] || usage
if [ "$1" = "--draft" ]; then
  [ $# -eq 1 ] || usage
  curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
    || fail "Ollama is not answering on port 11434: open the Ollama app or run 'ollama serve'"
  MODEL="$MODEL" exec python3 status.py
fi

now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "$now $*" >> status.txt
echo "$now status update posted: $*" >> ../05-postmortem/notes.txt
echo "posted: $now $*"
