#!/bin/bash
# Lab 04: gives https://shop.lab.test one hidden fault, so you can practise the troubleshooting checklist.
#   ./break-it.sh          pick a fault at random (never the same one twice in a row)
#   ./break-it.sh none     repair the site
#   ./break-it.sh tls      practise one fault on purpose: dns, port, tls or http
# The lab's servers (the dns and web containers) read the fault from /lab-state/.fault and set
# themselves up to match. Find the broken layer with ping, dig and curl, then name it with ./check.sh.
set -euo pipefail

STATE=/lab-state
FAULTS=(dns port tls http)

old=""
if [ -s "$STATE/.fault" ]; then
  old=$(cut -d' ' -f2 "$STATE/.fault" | base64 -d 2>/dev/null || true)
fi

if [ $# -gt 0 ]; then
  fault=$1
  case $fault in
    dns|port|tls|http|none) ;;
    *) echo "usage: ./break-it.sh [none|dns|port|tls|http]" >&2; exit 2 ;;
  esac
else
  fault=$old
  while [ "$fault" = "$old" ]; do
    fault=${FAULTS[RANDOM % ${#FAULTS[@]}]}
  done
fi

# The fault is stored base64-encoded, so a glance at the file does not give the answer away.
nonce="$(date +%s)$RANDOM"
printf '%s %s\n' "$nonce" "$(printf '%s' "$fault" | base64)" > "$STATE/.fault.new"
mv "$STATE/.fault.new" "$STATE/.fault"

echo "Setting up shop.lab.test ..."
ready=no
for _ in $(seq 1 30); do
  if [ "$(cat "$STATE/dns.ready" 2>/dev/null)" = "$nonce" ] \
     && [ "$(cat "$STATE/web.ready" 2>/dev/null)" = "$nonce" ]; then
    ready=yes
    break
  fi
  sleep 1
done
if [ "$ready" != yes ]; then
  echo "The lab's servers did not answer within 30 seconds." >&2
  echo "Leave the shell, run 'docker compose up -d dns web', open the shell again and rerun ./break-it.sh." >&2
  exit 1
fi
trust-lab-ca

if [ "$fault" = none ]; then
  echo "shop.lab.test is healthy again: curl https://shop.lab.test prints its welcome line."
  exit 0
fi
cat <<'EOF'
shop.lab.test now has one hidden fault.
A user reports: "https://shop.lab.test does not load for me."
Work the checklist with ping, dig and curl. When you know which layer is broken, name it:
  ./check.sh dns     ./check.sh port     ./check.sh tls     ./check.sh http
EOF
