#!/usr/bin/env bash
# tick.sh: print one line with the date, the time and the PATH this run got.
# start-cron.sh adds a crontab entry that runs it at the start of every minute:
#   * * * * * /lab/tick.sh >> /tmp/tick.log 2>&1
# Run it by hand too (./tick.sh) and compare the PATH with the lines cron writes.
set -euo pipefail

echo "$(date '+%F %T') tick, PATH=$PATH"
