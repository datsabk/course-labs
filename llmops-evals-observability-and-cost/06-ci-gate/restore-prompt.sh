#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
cp prompts/good.txt prompts/system.txt
echo "Restored prompts/system.txt to prompts/good.txt."
echo "Next: run 'act pull_request' to verify the CI quality gate passes."
