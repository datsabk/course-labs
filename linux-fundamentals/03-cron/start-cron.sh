#!/usr/bin/env bash
# start-cron.sh: start cron in the lab shell and add one crontab entry that runs tick.sh
# every minute, appending its output and its errors to /tmp/tick.log.
# Usage: ./start-cron.sh    (safe to run twice: it adds the entry only once)
set -euo pipefail

# The folder this script is in: /lab in the lab shell.
lab_dir=$(cd "$(dirname "$0")" && pwd)
entry="* * * * * $lab_dir/tick.sh >> /tmp/tick.log 2>&1"

# cron runs tick.sh by its path, so the file needs the x (execute) permission.
if [[ ! -x "$lab_dir/tick.sh" ]]; then
  echo "tick.sh is not executable: run chmod +x tick.sh, then try again" >&2
  exit 1
fi

# A container has no systemd to start services, so start the cron daemon here.
# Without -f, cron puts itself in the background and the prompt comes back.
if pgrep -x cron > /dev/null; then
  echo "cron is already running"
elif [[ $(id -u) -eq 0 ]]; then
  cron
  echo "Started cron"
else
  echo "cron is not running. On your own Linux machine, start it with: sudo systemctl start cron" >&2
  exit 1
fi

# Keep the entries the crontab already has, and add ours once.
# "crontab -l" fails when there is no crontab yet, so "|| true" turns that into an empty one.
current=$(crontab -l 2>/dev/null || true)
if grep -qF "$lab_dir/tick.sh" <<< "$current"; then
  echo "The crontab already has the tick.sh entry"
else
  # "crontab -" installs a new crontab read from standard input; printf ends each line
  # with the newline that cron needs after every entry.
  { [[ -z "$current" ]] || printf '%s\n' "$current"; printf '%s\n' "$entry"; } | crontab -
  echo "Added the tick.sh entry"
fi

echo "Your crontab now (crontab -l):"
crontab -l
echo "cron runs tick.sh at the start of every minute. In two minutes, run: cat /tmp/tick.log"
