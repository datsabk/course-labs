#!/usr/bin/env bash
# generate-traffic.sh: sends a mix of requests to shop-demo-otel, so that Jaeger has traces to search
# (lesson 15, View and Search Traces in Jaeger). Run it from this folder while shop-demo-otel is up:
#
#   ./generate-traffic.sh        50 rounds: 200 checkouts, 100 product lists and 5 reports (20 to 30 seconds)
#   ./generate-traffic.sh 100    100 rounds instead of 50
#
# Each round sends four GET /checkout and two GET /products at the same time, and every tenth round then sends
# one GET /report on its own (it is CPU-heavy, so it runs alone and does not slow the checkouts down).
# With the defaults in docker-compose.yml, about 5% of checkouts take about 1 second (a slow payment) and about
# 3% fail with HTTP 500, so 200 checkouts give roughly 10 slow and 6 failed ones. They are random: your numbers
# will differ from run to run.
# "Permission denied"? Make the script executable once with: chmod +x generate-traffic.sh, or run: bash generate-traffic.sh
set -euo pipefail

url="${SHOP_URL:-http://localhost:8001}"
rounds="${1:-50}"

case "$rounds" in
  ''|*[!0-9]*|0) echo "usage: $0 [rounds]   rounds is a whole number above 0 (default 50)" >&2; exit 2 ;;
esac

if ! curl -fsS -o /dev/null --max-time 3 "$url/health"; then
  echo "shop-demo-otel does not answer on $url. Start it with: docker compose up -d --build shop-demo-otel" >&2
  exit 1
fi

results=$(mktemp)
trap 'rm -f "$results"' EXIT

hit() {  # one GET request; appends "<path> <HTTP status>" to the results file (000 = no answer)
  local code
  code=$(curl -s -o /dev/null --max-time 10 -w '%{http_code}' "$url$1") || code="000"
  echo "$1 $code" >> "$results"
}

echo "Sending $rounds rounds of requests to $url ..."
for round in $(seq 1 "$rounds"); do
  for _ in 1 2 3 4; do hit /checkout & done
  hit /products &
  hit /products &
  wait
  if [ $((round % 10)) -eq 0 ]; then
    hit /report
    echo "  round $round of $rounds done"
  fi
done

total=$(wc -l < "$results" | tr -d ' ')
checkouts=$(grep -c '^/checkout ' "$results" || true)
failed=$(grep -c '^/checkout 500$' "$results" || true)
unexpected=$(grep -cvE ' (200|500)$' "$results" || true)

echo "Done: $total requests, $checkouts of them GET /checkout; $failed checkouts failed with HTTP 500."
if [ "$unexpected" -gt 0 ]; then
  echo "$unexpected requests got no answer or an unexpected status. Check: docker compose ps shop-demo-otel" >&2
fi
echo "Wait about 10 seconds for the last batch of spans, then open http://localhost:16686 and search the"
echo "service shop-demo-otel."
