#!/usr/bin/env bash
# Puts the shop app back exactly as shop/ describes it, after you broke it on
# purpose. It deletes the four Deployments and applies shop/ again, so any
# change made with kubectl set, edit or patch is gone. Monitoring and the model
# are not touched.
set -euo pipefail
cd "$(dirname "$0")"

CTX=kind-incident-lab

kubectl --context "$CTX" -n shop delete deployment cart payment checkout loadgen --ignore-not-found
kubectl --context "$CTX" apply -k shop/
for app in cart payment checkout loadgen; do
  kubectl --context "$CTX" -n shop rollout status "deployment/$app" --timeout=180s
done
echo "shop app reset: every Deployment matches shop/ again"
