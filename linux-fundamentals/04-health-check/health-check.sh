#!/usr/bin/env bash
# health-check.sh: a server health check.
# Measures disk, memory, load, one systemd service and one web page, prints one OK, WARN
# or SKIP line for each, then a summary, and appends every line to LOG_FILE.
# Exit code: 0 if no check warned, 1 if at least one did.
# Usage: ./health-check.sh
set -euo pipefail
export LC_ALL=C   # numbers with a dot: 0.52, not 0,52

# ----- Settings: change these -----
DISK_PATH="/"                      # the filesystem to check
DISK_MAX=80                        # WARN above this % used
MEM_MIN=10                         # WARN below this % available
LOAD_MAX=$(nproc)                  # WARN at this 5-minute load (a whole number)
SERVICE="nginx"                    # a systemd service that must be active
URL="http://web/"                  # a page that must answer 200
LOG_FILE="/tmp/health-check.log"   # every line is also appended here

# log MESSAGE: print the date, the time and the message, and append the line to LOG_FILE.
log() {
  echo "$(date '+%F %T') $1" | tee -a "$LOG_FILE"
}

# Each check prints one line and returns 0 for OK (or SKIP) and 1 for WARN.
# set -e is off inside them (they are called with ||), so each one tests its own result.

check_disk() {
  local used
  # field 5 of df -P is the percent used, such as 41%
  used=$(df -P "$DISK_PATH" | awk 'NR == 2 { sub(/%/, "", $5); print $5 }')
  if [[ -z "$used" ]]; then
    log "WARN disk: cannot read $DISK_PATH"
    return 1
  elif [[ $used -gt $DISK_MAX ]]; then
    log "WARN disk: $DISK_PATH is $used% full (limit $DISK_MAX%)"
    return 1
  fi
  log "OK   disk: $DISK_PATH is $used% full (limit $DISK_MAX%)"
  return 0
}

check_memory() {
  local avail
  # free -m prints sizes in MiB; on the Mem: line, field 2 is total and field 7 is available.
  avail=$(free -m | awk '/^Mem:/ { printf "%d", $7 * 100 / $2 }')
  if [[ -z "$avail" ]]; then
    log "WARN memory: cannot read free"
    return 1
  elif [[ $avail -lt $MEM_MIN ]]; then
    log "WARN memory: $avail% available (minimum $MEM_MIN%)"
    return 1
  fi
  log "OK   memory: $avail% available (minimum $MEM_MIN%)"
  return 0
}

check_load() {
  local load
  # uptime ends with three load averages, such as "0.52, 0.58, 0.59". The second to
  # last field is the 5-minute one; sub() drops its comma.
  load=$(uptime | awk '{ sub(/,/, "", $(NF-1)); print $(NF-1) }')
  if [[ -z "$load" ]]; then
    log "WARN load: cannot read uptime"
    return 1
  elif [[ ${load%.*} -ge $LOAD_MAX ]]; then   # ${load%.*} drops the decimals: 0.58 gives 0
    log "WARN load: $load over 5 minutes (limit $LOAD_MAX)"
    return 1
  fi
  log "OK   load: $load over 5 minutes (limit $LOAD_MAX)"
  return 0
}

check_service() {
  # /run/systemd/system exists only when systemd runs the machine. A container has none.
  if [[ ! -d /run/systemd/system ]]; then
    log "SKIP service: no systemd here, $SERVICE not checked"
    return 0
  fi
  if systemctl is-active --quiet "$SERVICE"; then
    log "OK   service: $SERVICE is active"
    return 0
  fi
  log "WARN service: $SERVICE is $(systemctl is-active "$SERVICE")"
  return 1
}

check_url() {
  local code
  # --write-out prints only the HTTP status code; 000 means no answer at all.
  code=$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 "$URL")
  if [[ "$code" != "200" ]]; then
    log "WARN web: $URL answered $code (expected 200)"
    return 1
  fi
  log "OK   web: $URL answered $code"
  return 0
}

# ----- Main part: run every check, even after a WARN, and count the warnings -----
warnings=0
check_disk    || warnings=$((warnings + 1))
check_memory  || warnings=$((warnings + 1))
check_load    || warnings=$((warnings + 1))
check_service || warnings=$((warnings + 1))
check_url     || warnings=$((warnings + 1))

if [[ $warnings -gt 0 ]]; then
  log "SUMMARY: $warnings WARN, exit code 1"
  exit 1
fi
log "SUMMARY: 0 WARN, exit code 0"
exit 0
