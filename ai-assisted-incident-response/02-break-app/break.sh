#!/usr/bin/env bash
# The lab's failure menu: injects one known fault into the shop app from
# ../01-lab-setup, so you can learn what each fault looks like in kubectl.
# Run one fault at a time, and put the app back with ../01-lab-setup/reset.sh.
#
#   ./break.sh env     # checkout gets a PAYMENT_URL without http:// and exits at start-up
#   ./break.sh oom     # cart gets a 32Mi memory limit, too low for its 40 MiB price cache
#   ./break.sh image   # payment gets an image tag that does not exist
#   ./break.sh         # prints this menu
set -euo pipefail

CTX=kind-incident-lab            # every command names the lab's context, never your current one
NS=shop
BAD_IMAGE=python:3.14.11-slimm   # one letter too many: there is no such tag

fail() { echo "FAILED: $*" >&2; exit 1; }

usage() {
  cat <<'EOF'
usage: ./break.sh FAULT

  env     checkout gets a bad PAYMENT_URL and crashes at start-up
  oom     cart gets a 32Mi memory limit and is OOM-killed
  image   payment gets an image tag that does not exist

Undo a fault with ../01-lab-setup/reset.sh
EOF
}

[ $# -eq 1 ] || { usage; exit 2; }
case "$1" in
  env)   app=checkout ;;
  oom)   app=cart ;;
  image) app=payment ;;
  *)     usage; exit 2 ;;
esac

kubectl --context "$CTX" -n "$NS" get deployment "$app" >/dev/null 2>&1 \
  || fail "cannot find deployment/$app in namespace $NS: start Docker, then run ../01-lab-setup/setup.sh"

# One fault at a time, so every symptom you read is one you caused. A Deployment
# on the Recreate strategy (set below) still carries an earlier fault.
active="$(kubectl --context "$CTX" -n "$NS" get deployments \
  -o jsonpath='{.items[?(@.spec.strategy.type=="Recreate")].metadata.name}')"
[ -z "$active" ] || fail "a fault is still active in: $active. Run ../01-lab-setup/reset.sh first"

# With the default RollingUpdate strategy and one replica, Kubernetes keeps the
# old, healthy pod serving until the new one is ready, so a bad change stalls
# instead of taking the service down. Recreate stops the old pod first, so the
# fault really reaches the shop. reset.sh puts RollingUpdate back.
kubectl --context "$CTX" -n "$NS" patch deployment "$app" --type=json \
  -p '[{"op":"replace","path":"/spec/strategy","value":{"type":"Recreate"}}]' >/dev/null

case "$1" in
  env)
    # The scheme is missing: http://payment:8080 is the working value.
    kubectl --context "$CTX" -n "$NS" set env deployment/checkout PAYMENT_URL=payment:8080
    ;;
  oom)
    # The price cache alone needs 40 MiB. A request may not be larger than its
    # limit, so the request comes down with the limit.
    kubectl --context "$CTX" -n "$NS" set resources deployment/cart \
      --limits=memory=32Mi --requests=memory=32Mi
    ;;
  image)
    kubectl --context "$CTX" -n "$NS" set image deployment/payment "app=$BAD_IMAGE"
    ;;
esac

echo "fault $1 injected into deployment/$app"
echo "watch it:  kubectl get pods -n $NS -w"
echo "undo it:   ../01-lab-setup/reset.sh"
