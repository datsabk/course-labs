#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
cp prompts/worse.txt prompts/system.txt
echo "Switched prompts/system.txt to prompts/worse.txt (simulated bad PR)."
echo "Next: run 'act pull_request' to watch the CI quality gate fail."
