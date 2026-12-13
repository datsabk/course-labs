#!/usr/bin/env bash
# Checks the model's last answer against the evidence it was given, claim by claim.
#
#   ./verify.sh          # the newest triage run in out/
#   ./verify.sh cart     # the run for one app, in out/cart/
#
# It reads out/APP/answer.txt and out/APP/bundle.txt, prints each claim next to
# the bundle line that holds its quoted evidence (or NO EVIDENCE), and saves the
# result to out/APP/verify.txt. It runs no kubectl command and changes nothing:
# you run the read-only checks yourself, and you make the fix.
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "FAILED: $*" >&2; exit 1; }

if [ $# -eq 0 ]; then
  newest="$(ls -t out/*/answer.txt 2>/dev/null | head -n 1 || true)"
  [ -n "$newest" ] || fail "no triage run found in out/: run ./triage.sh first, such as ./triage.sh shop cart"
  APP="$(basename "$(dirname "$newest")")"
elif [ $# -eq 1 ]; then
  APP="$1"
else
  echo "usage: ./verify.sh [APP]   (for example: ./verify.sh cart)" >&2
  exit 2
fi

name='^[a-z0-9]([-a-z0-9]*[a-z0-9])?$'   # Kubernetes names: also keeps out/APP inside this folder
[[ "$APP" =~ $name ]] || fail "the app must be a Kubernetes name, such as: cart"
[ -f "out/$APP/answer.txt" ] && [ -f "out/$APP/bundle.txt" ] \
  || fail "no answer or bundle in out/$APP/: run ./triage.sh shop $APP first"

python3 verify.py "out/$APP"
