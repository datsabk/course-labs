#!/usr/bin/env bash
# generate-errors.sh: make shop-demo fail many checkouts, so the Grafana alert rule of lesson 11 fires.
#
#   ./generate-errors.sh        about half of all checkouts fail with HTTP 500 (CHECKOUT_ERROR_RATE=0.5)
#   ./generate-errors.sh stop   back to the normal 3% (CHECKOUT_ERROR_RATE=0.03)
#
# It recreates the shop-demo container with a new CHECKOUT_ERROR_RATE: docker-compose.yml reads that variable
# from the environment and uses 0.03 when it is not set. loadgen keeps sending traffic. Checkouts are about a
# quarter of all requests, so the error ratio climbs from about 0.7% to about 12%.
# "Permission denied"? Make the script executable once with: chmod +x generate-errors.sh
set -euo pipefail
cd "$(dirname "$0")"   # run docker compose from this folder, wherever the script is called from

case "${1:-start}" in
  start) rate=0.5 ;;
  stop)  rate=0.03 ;;
  *) echo "usage: $0 [stop]" >&2; exit 2 ;;
esac

CHECKOUT_ERROR_RATE="$rate" docker compose up -d shop-demo
echo "shop-demo now fails a share of $rate of checkouts with HTTP 500."
if [ "$rate" = "0.5" ]; then
  echo "Watch http://localhost:3000/alerting/list: Pending in about 2 minutes, Firing about a minute later."
  echo "Then run: docker compose logs webhook    Undo with: ./generate-errors.sh stop"
fi
