# Lab 04: Load Test an LLM Endpoint

A small Python 3 standard-library load tester (no extra packages needed) that sends concurrent streaming chat requests to your `llama-server` pod and prints a summary table of latency, throughput, and errors.

## Prerequisites

- The `ai-lab` `kind` cluster from `01-lab-setup/` is running.
- The `llm` Deployment and Service from `03-rollouts/` are deployed and ready:

```bash
kubectl rollout status deploy/llm
```

If `deploy/llm` is not running yet, apply it from `../03-rollouts/`:

```bash
kubectl apply -f ../03-rollouts/service.yaml -f ../03-rollouts/v1.yaml
kubectl rollout status deploy/llm
```

## Ports used

This lab connects to the `ClusterIP` Service `llm` on port `8080`, forwarded to `127.0.0.1` port `8080` on your laptop only (never bind to `0.0.0.0`).

## Start

1. In a second terminal, open the localhost port-forward:

```bash
kubectl port-forward --address 127.0.0.1 svc/llm 8080:8080
```

2. Back in this folder, make `load-test.sh` executable and run the stepped load test:

```bash
chmod +x load-test.sh
./load-test.sh --users 1,2,4
```

Optional flags:

- `--requests N`: fixed number of requests per concurrency level (default: `max(users * 2, 4)`).
- `--max-tokens N`: maximum generated tokens per request (default: `64`).
- `--timeout S`: per-request timeout in seconds (default: `60`).
- `--url URL`: target base URL (default: `http://127.0.0.1:8080`).

## Check

When everything works, you should see a header row followed by one row per user count showing `OK/Total`, `Err`, `TTFT p50`, `Total p50`, `Total p95`, `Tok/s`, and `Req/min`.

To confirm it ran against your live server:

- `OK/Total` shows all requests succeeding (for example `4/4` or `8/8`) at low concurrency.
- `TTFT p50` is smaller than `Total p50` because tokens stream back as they are generated.

## Stop

This script exits on its own when the test finishes. Close the port-forward terminal with Ctrl+C when you are done. Keep `deploy/llm` running if you are moving on to `05-keda/`.
