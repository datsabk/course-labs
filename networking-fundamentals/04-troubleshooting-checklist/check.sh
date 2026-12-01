#!/bin/bash
# Lab 04: checks your answer. Which layer did ./break-it.sh break?
#   ./check.sh dns     the name has no DNS record
#   ./check.sh port    nothing is listening on the site's port
#   ./check.sh tls     the certificate is rejected
#   ./check.sh http    the site answers with an error status
# Run it with no answer and it asks you.

STATE=/lab-state
line=$(cat "$STATE/.fault" 2>/dev/null || true)
fault=$(printf '%s' "${line#* }" | base64 -d 2>/dev/null || true)
if [ -z "$line" ] || [ -z "$fault" ] || [ "$fault" = none ]; then
  echo "Nothing is broken right now: run ./break-it.sh first."
  exit 1
fi

answer=${1:-}
if [ -z "$answer" ]; then
  read -r -p "Which layer is broken (dns, port, tls or http)? " answer
fi
answer=$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')
case $answer in
  dns|name) answer=dns ;;
  port|refused|connection) answer=port ;;
  tls|ssl|cert|certificate) answer=tls ;;
  http|status|app|application) answer=http ;;
  *) echo "Answer with one word: dns, port, tls or http."; exit 2 ;;
esac

if [ "$answer" != "$fault" ]; then
  echo "Not quite: the broken layer is not $answer."
  echo "Go back to the first check that failed and read its exact message."
  exit 1
fi

case $fault in
  dns)  echo "Correct: DNS. shop.lab.test had no A record, so every lookup ended in NXDOMAIN." ;;
  port) echo "Correct: the port. The server was up, but nothing listened on port 443, so connections were refused." ;;
  tls)  echo "Correct: TLS. The certificate had expired, so curl would not trust the site." ;;
  http) echo "Correct: HTTP. DNS, the connection and TLS all worked; the site answered 503 Service Temporarily Unavailable." ;;
esac
echo "Run ./break-it.sh for another fault, or ./break-it.sh none to repair the site."
