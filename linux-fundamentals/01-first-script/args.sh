#!/usr/bin/env bash
# args.sh: show what a script receives as its arguments.
# Run it with:   bash args.sh "Asha Rao" Ravi
set -euo pipefail

echo "Script: $0"
echo "First argument: $1"
echo "Number of arguments: $#"
# printf repeats its pattern for each argument: one per line, in brackets.
printf '[%s]\n' "$@"
