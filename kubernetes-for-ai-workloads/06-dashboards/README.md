# Lab 06: Inference Latency Dashboards in Grafana

Provision a Prometheus `ServiceMonitor`, import a pre-built Grafana dashboard via ConfigMap sidecar discovery, add Prometheus alert rules, and watch live inference metrics move under load.

## Prerequisites

- The `ai-lab` `kind` cluster from `01-lab-setup/` is running with Prometheus and Grafana in namespace `monitoring`.
- The `llm` Deployment and Service are running in namespace `default` with at least one warm replica. After `05-keda/scale-to-zero.yaml` (or deleting the `ScaledObject`, since KEDA does not restore replicas by default), `deploy/llm` may be at `0/0`. Restore it with `kubectl apply -f ../05-keda/scaledobject.yaml` (sets `minReplicaCount: 1`), or `kubectl scale deploy/llm --replicas=1` if no `ScaledObject` exists, then run `kubectl wait --for=jsonpath='{.spec.replicas}'=1 deploy/llm --timeout=60s` followed by `kubectl rollout status deploy/llm`.

## Ports used

Every port-forward binds to `127.0.0.1` only (never `0.0.0.0`):

- **Grafana UI**: local port `3000` -> `svc/monitoring-grafana` port `80` (username `admin`, dummy password `lab-admin`).
- **Prometheus UI**: local port `9090` -> `svc/monitoring-kube-prometheus-prometheus` port `9090`.
- **Model server (`svc/llm`)**: local port `8080` -> `svc/llm` port `8080` (for running the load test).

## Start

1. Import the `ServiceMonitor`, Grafana dashboard ConfigMap, and `PrometheusRule`:

```bash
chmod +x import-dashboard.sh load-test.sh
./import-dashboard.sh
```

2. Open port-forwards in separate terminals (localhost only):

```bash
# Terminal 1: Grafana
kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-grafana 3000:80

# Terminal 2: Model server for the load test
kubectl port-forward --address 127.0.0.1 svc/llm 8080:8080
```

3. Open `http://127.0.0.1:3000`, log in with `admin` / `lab-admin`, and open **Dashboards -> LLM Inference Latency & Throughput**.

4. Run a load test with 4 concurrent users and 40 requests (roughly a minute of load so Prometheus and the HPA have time to react):

```bash
./load-test.sh --users 4 --requests 40
```

## Check

Check that the dashboard ConfigMap and alert rule exist:

```bash
kubectl get servicemonitor llm -n default
kubectl get configmap llm-inference-dashboard -n monitoring -o jsonpath='{.metadata.labels.grafana_dashboard}{"\n"}'
kubectl get prometheusrule llm-inference-alerts -n monitoring
```

You should see:

- `llm` listed under `ServiceMonitor` in namespace `default`.
- `1` printed for the `grafana_dashboard` label on `llm-inference-dashboard`.
- `llm-inference-alerts` listed under `PrometheusRule` in namespace `monitoring`.
- In Grafana, the **Active & Queued Requests**, **Generation Latency per Token (s)**, and **Tokens per Second** panels move while `./load-test.sh --users 4 --requests 40` runs, and client-side p95 latency appears in the terminal summary from `load-test.sh`. If the `ScaledObject` from `05-keda/` is active, **KEDA Replicas** steps from `1` to `2` (4 ÷ 2) after up to about 25 seconds and stays at `2` through the 120-second stabilization window while **Pod Restarts** stays at `0`.

> **Note:** `llama-server` exposes counters and gauges (`llamacpp:*`) rather than native latency histogram buckets or HTTP error counters. Use the **Generation Latency per Token** panel in this lab, and add a reverse proxy or `vLLM` in production for true p95/p99 latency histograms and 5xx error rates.

## Stop

Remove the dashboard ConfigMap and alert rule (keep `servicemonitor.yaml` if KEDA in `05-keda/` still uses it):

```bash
kubectl delete configmap llm-inference-dashboard -n monitoring
kubectl delete -f alert-rule.yaml
```
