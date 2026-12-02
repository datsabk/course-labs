#!/usr/bin/env bash
# check-sizes.sh: list a folder's files and warn about large ones.
# Usage: ./check-sizes.sh FOLDER
set -euo pipefail

LIMIT=1000000   # bytes (1 MB): change it and run again

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 FOLDER" >&2
  exit 1
elif [[ ! -d "$1" ]]; then
  echo "Not a folder: $1" >&2
  exit 1
fi

folder="$1"
large=0

for file in "$folder"/*; do
  if [[ ! -f "$file" ]]; then
    echo "skip: $file is not a regular file"
    continue
  fi
  size=$(stat -c %s "$file")   # on macOS: stat -f %z "$file"
  if [[ $size -gt $LIMIT ]]; then
    echo "WARNING: $file is $size bytes, over $LIMIT"
    large=$((large + 1))
  else
    echo "ok: $file is $size bytes"
  fi
done

echo "Files over the limit: $large"
