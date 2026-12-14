# Lab 03: Probes and Rollouts Without Downtime

Hands-on manifests and a load script for practicing startup, readiness, and liveness probes alongside zero-downtime rolling updates and rollbacks on the `ai-lab` `kind` cluster.

## Prerequisites

- The `ai-lab` cluster from `01-lab-setup/` is running with `/models/qwen2.5-0.5b-instruct-q4_k_m.gguf` mounted on the node.
- Stop any previous port-forward on port `8080` and delete `02-serve-model/` if it is still running so both deployments do not compete for memory on a laptop:

```bash
kubectl delete -f ../02-serve-model/ --ignore-not-found
```

## Ports used

This lab exposes the `ClusterIP` Service `llm` on port `8080` inside the cluster. The default rollout test runs inside the cluster via `load.sh --in-cluster` so requests load-balance across both pods through `http://llm:8080`. If you forward the Service manually to send a one-off request, bind only to `127.0.0.1` port `8080` (never `0.0.0.0`).

## Start

1. Apply the Service and `v1` Deployment:

```bash
kubectl apply -f service.yaml -f v1.yaml
kubectl rollout status deploy/llm
```

2. Make `load.sh` executable and start it in `--in-cluster` mode (it runs a temporary `curlimages/curl:8.11.1` pod named `llm-load` hitting `http://llm:8080/v1/chat/completions`), then apply `v2.yaml` (which changes `version` to `v2` and `--ctx-size` to `4096`):

```bash
chmod +x load.sh
./load.sh --in-cluster &
kubectl apply -f v2.yaml
kubectl rollout status deploy/llm
```

## Check

When everything works, you should see:

- `kubectl rollout status deploy/llm` reports `deployment "llm" successfully rolled out`.
- `load.sh --in-cluster` prints `status=200 OK` during the swap and, when stopped with `kill %1` (or Ctrl+C in the foreground), reports `Load summary: <N> requests, 0 failed`.
- `kubectl rollout history deploy/llm` lists revisions `1` and `2`.

To practice a rollback:

```bash
kubectl rollout undo deploy/llm
kubectl rollout status deploy/llm
```

## Stop

Stop the background load script (which also deletes pod `llm-load`), and delete the lab resources:

```bash
kill %1 2>/dev/null || true
kubectl delete pod llm-load --ignore-not-found
kubectl delete -f service.yaml -f v1.yaml --ignore-not-found
```
