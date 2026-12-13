#!/usr/bin/env bash
# Faults that make the lab's alert rules fire. Two are new in this folder, and
# the three from ../02-break-app are passed through, so one menu covers every rule:
#
#   ./break.sh errors   # payment fails half of all charges     -> CheckoutHighErrorRate
#   ./break.sh slow     # payment takes 0.7 s for every charge   -> CheckoutHighLatency
#   ./break.sh oom      # cart is OOM-killed again and again      -> ShopPodRestarting (and errors)
#   ./break.sh env      # checkout crashes at start-up            -> ShopPodRestarting (and errors)
#   ./break.sh image    # payment's image cannot be pulled        -> CheckoutHighErrorRate
#   ./break.sh          # prints this menu
#
# One fault at a time. Undo it with ../01-lab-setup/reset.sh.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab   # every command names the lab's context, never your current one
NS=shop

fail() { echo "FAILED: $*" >&2; exit 1; }

usage() {
  cat <<'EOF'
usage: ./break.sh FAULT

  errors  payment fails half of all charges with 500   (CheckoutHighErrorRate)
  slow    payment takes 0.7 s for every charge         (CheckoutHighLatency)
  oom     cart is OOM-killed, from ../02-break-app      (ShopPodRestarting)
  env     checkout crashes, from ../02-break-app        (ShopPodRestarting)
  image   payment cannot start, from ../02-break-app    (CheckoutHighErrorRate)

Undo a fault with ../01-lab-setup/reset.sh
EOF
}

[ $# -eq 1 ] || { usage; exit 2; }
case "$1" in
  errors) setting=FAIL_PERCENT=50 ;;   # half of all charges answer 500
  slow)   setting=DELAY_MS=700 ;;      # 0.7 s per charge, under checkout's 2 s timeout
  env|oom|image) exec bash ../02-break-app/break.sh "$1" ;;
  *)      usage; exit 2 ;;
esac

kubectl --context "$CTX" -n "$NS" get deployment payment >/dev/null 2>&1 \
  || fail "cannot find deployment/payment in namespace $NS: start Docker, then run ../01-lab-setup/setup.sh"

# The fault settings arrived in shop.py with this lab. A cluster set up with an
# older copy ignores them; reset.sh loads the current shop.py into the cluster.
code="$(kubectl --context "$CTX" -n "$NS" get configmap shop-code -o jsonpath='{.data.shop\.py}')"
grep -q FAIL_PERCENT <<<"$code" \
  || fail "the cluster runs an older shop.py without the fault settings: run ../01-lab-setup/reset.sh, then try again"

# One fault at a time, marked the same way as in ../02-break-app: a Deployment on
# the Recreate strategy still carries a fault.
active="$(kubectl --context "$CTX" -n "$NS" get deployments \
  -o jsonpath='{.items[?(@.spec.strategy.type=="Recreate")].metadata.name}')"
[ -z "$active" ] || fail "a fault is still active in: $active. Run ../01-lab-setup/reset.sh first"

# Recreate stops the old pod before the new one starts, so every charge meets the
# fault. reset.sh puts the default RollingUpdate strategy back.
kubectl --context "$CTX" -n "$NS" patch deployment payment --type=json \
  -p '[{"op":"replace","path":"/spec/strategy","value":{"type":"Recreate"}}]' >/dev/null
kubectl --context "$CTX" -n "$NS" set env deployment/payment "$setting"

echo "fault $1 injected into deployment/payment ($setting)"
echo "watch it:  ./show-alerts.sh, or the Prometheus alerts page (README.md)"
echo "undo it:   ../01-lab-setup/reset.sh"
