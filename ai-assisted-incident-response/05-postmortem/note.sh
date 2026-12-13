#!/usr/bin/env bash
# Adds one line to notes.txt, stamped with the time now in UTC: what you saw, ran or
# decided during an incident. draft.sh reads notes.txt into the event list.
#
#   ./note.sh "ran kubectl logs deployment/payment -n shop --tail=20: half the lines are POST /pay 500"
#   ./note.sh "decision: put the shop back with ../01-lab-setup/reset.sh"
#
# Quote the note, so the shell leaves characters such as | > ; & ( ) alone.
# For something you did earlier, add the line to notes.txt yourself, starting with
# the UTC time it happened, such as: 10:47Z ran ../01-lab-setup/reset.sh
# It changes nothing else.
set -euo pipefail
cd "$(dirname "$0")"

[ $# -gt 0 ] || { echo "usage: ./note.sh \"what you saw, ran or decided\"" >&2; exit 2; }
line="$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"
echo "$line" >> notes.txt
echo "noted: $line"
