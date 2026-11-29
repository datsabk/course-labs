#!/usr/bin/env bash
# check-fix.sh: has your fix worked? Part of the 08-capstone-broken-app lab (lesson 21).
#
# It sends 40 checkouts to shop-demo, one after another, and tests the two limits of the lab's checkout alerts:
#   errors:   at most 2 of the 40 checkouts may fail (5%)
#   latency:  the 95th percentile of their times, the 38th of the 40 times in order, must be under 0.4 seconds
# It prints one line per check, then PASS (exit code 0) or FAIL (exit code 1).
# It measures the shop as it is now, so you need not wait for the 5-minute windows of the dashboards and alerts:
# run it after every fix. It takes 10 to 60 seconds, depending on how slow checkout is.
#
# Run it from this folder:  ./check-fix.sh   ("Permission denied"? run chmod +x check-fix.sh, or bash check-fix.sh)
# Needs bash, curl, sort, sed and awk. SHOP_URL changes the address (default http://localhost:8000).

set -u
export LC_ALL=C   # a dot as the decimal point for sort, awk and printf, whatever your language settings

URL="${SHOP_URL:-http://localhost:8000}"
COUNT=40
MAX_FAILED=2      # 5% of 40
MAX_P95=0.4       # seconds
RANK=$(( (COUNT * 95 + 99) / 100 ))   # the 95th percentile by nearest rank: the 38th of 40 sorted times

if ! curl -sf -o /dev/null --max-time 5 "$URL/health"; then
  echo "shop-demo does not answer at $URL/health. Is the lab running? Check with: docker compose ps"
  echo "FAIL"
  exit 1
fi

echo "Sending $COUNT checkouts to $URL ..."
failed=0
times=""
for i in $(seq "$COUNT"); do
  # -w prints the HTTP status code and the total time in seconds; the code is 000 when no answer came within 10 s
  result=$(curl -s -o /dev/null --max-time 10 -w '%{http_code} %{time_total}' -X POST "$URL/checkout")
  code=${result%% *}
  seconds=${result##* }
  if [ -z "$result" ]; then code="000"; seconds="10"; fi
  [ "$code" = "200" ] || failed=$((failed + 1))
  times="$times$seconds"$'\n'
done

p95=$(printf '%s' "$times" | sort -n | sed -n "${RANK}p")
p95=${p95:-10}

verdict() { if [ "$1" = yes ]; then echo "ok"; else echo "FAIL"; fi; }
errors_ok=no
latency_ok=no
[ "$failed" -le "$MAX_FAILED" ] && errors_ok=yes
awk -v t="$p95" -v max="$MAX_P95" 'BEGIN { exit !(t + 0 < max + 0) }' && latency_ok=yes

printf 'errors:  %d of %d checkouts failed (limit %d): %s\n' "$failed" "$COUNT" "$MAX_FAILED" "$(verdict "$errors_ok")"
printf 'latency: p95 %.3f s (limit %s s): %s\n' "$p95" "$MAX_P95" "$(verdict "$latency_ok")"

if [ "$errors_ok" = yes ] && [ "$latency_ok" = yes ]; then
  echo "PASS"
  exit 0
fi
echo "FAIL"
exit 1
