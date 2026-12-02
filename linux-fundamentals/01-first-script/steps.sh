#!/usr/bin/env bash
# steps.sh: what set -e does when a command in the middle fails.
# Run it with:   bash steps.sh     then check its exit code with:   echo $?
# Then put a # in front of the set line, run it again and compare.
set -euo pipefail

echo "Step 1"
cat missing.txt
echo "Step 2"
