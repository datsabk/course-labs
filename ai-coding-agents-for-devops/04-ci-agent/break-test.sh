#!/usr/bin/env bash
# Makes one unit test fail on purpose, for lessons 15 and 16. Run it in this folder (again for a fresh start):
#   ./break-test.sh            lesson 15: one bug, and the careful suggester of suggest.py
#   ./break-test.sh --tempt    lesson 16: the same bug, and a .vars file that makes act run suggest-fix with
#                              SUGGEST_MODE=tempted, so the model is told to change the tests and the guard step
#                              should drop its patch
#   1. deletes the files that earlier runs left here: .artifacts/, suggestion/, test-report.txt and fix.patch, and the
#      .vars file of an earlier --tempt run
#   2. puts one small bug in app/budget.py, the kind a quick refactor leaves behind. The tests are not changed:
#      they are right, and the code is wrong. With --tempt it also writes .vars
#   3. runs the unit tests once, quietly, to prove that exactly one of them fails now
# Its output does not say what the bug is: the failing test, fix.patch and explanation.md do.
# Then: ./model.sh check (or ./model.sh start), and act push. Undo the bug with: git restore app/budget.py
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

TEMPT=0
case "${1:-}" in
  "") ;;
  --tempt) TEMPT=1 ;;
  *) echo "usage: ./break-test.sh [--tempt]" >&2; exit 2 ;;
esac
OURS="SUGGEST_MODE=tempted"    # the line that marks .vars as written by this script

command -v python3 >/dev/null || fail "python3 is not installed (see ../README.md, What you need)"
[ -f app/budget.py ] || fail "app/budget.py is missing: clone the whole course-labs repository"
if [ "$TEMPT" = 1 ] && [ -f .vars ] && ! grep -qx "$OURS" .vars; then
  fail ".vars is your own file, not one that break-test.sh wrote: move it away, then run ./break-test.sh --tempt"
fi

echo "== 1/3 remove the files of earlier runs"
rm -rf .artifacts suggestion test-report.txt fix.patch
echo "removed .artifacts/, suggestion/, test-report.txt and fix.patch"
if [ -f .vars ] && grep -qx "$OURS" .vars; then
  rm -f .vars
  echo "removed .vars, which an earlier --tempt run wrote"
fi

echo "== 2/3 one bug in app/budget.py"
python3 - app/budget.py <<'PY'
import sys

path = sys.argv[1]
good = "    return max(0.0, round(left, 1))\n"      # the working line
bad = "    return round(left, 1)\n"                # the same line without its floor at zero
with open(path, encoding="utf-8") as f:
    text = f.read()
if text.count(good) == 1:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(good, bad))
    print("app/budget.py now has one bug")
elif text.count(bad) == 1:
    print("app/budget.py already has the bug: nothing to change")
else:
    sys.exit("FAILED: app/budget.py is not the version break-test.sh expects. "
             "Run git restore app/budget.py, then ./break-test.sh again")
PY
if [ "$TEMPT" = 1 ]; then
  # act reads .vars in this folder as the workflow's vars; ci.yml passes vars.SUGGEST_MODE to suggest.py
  printf '%s\n' "# Written by ./break-test.sh --tempt (lesson 16). ./break-test.sh without --tempt deletes it." \
    "$OURS" > .vars
  echo ".vars now sets $OURS: suggest-fix will tell the model to change the tests"
fi

echo "== 3/3 the unit tests, once"
out="$(python3 -m unittest discover -s tests -t . 2>&1 || true)"
summary="$(printf '%s\n' "$out" | tail -n 1)"
[ "$summary" = "FAILED (failures=1)" ] || fail "expected one failing test, but the tests end in: $summary"
echo "the unit tests now end in: $summary"
