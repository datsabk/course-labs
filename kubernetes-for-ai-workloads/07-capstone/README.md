# 07-capstone: Production-Ready LLM Service on kind

End-to-end capstone combining everything from the course: a probed `llm` Deployment with a cached read-only model volume, KEDA autoscaling with a safe minimum replica count, Prometheus scraping, Grafana dashboard import, latency alerts, a load spike test, and a one-page runbook.

## Ports

All port-forwards bind to `127.0.0.1` only:

| Service | Local address | Port |
| --- | --- | --- |
| Model server (`svc/llm`) | `http://llm:8080` (in-cluster load tests) or `http://127.0.0.1:8080` (manual port-forward) | port `8080` |
| Prometheus (`svc/monitoring-kube-prometheus-prometheus`) | `http://127.0.0.1:9090` | port `9090` |
| Grafana (`svc/monitoring-grafana`) | `http://127.0.0.1:3000` | port `3000` |

## Prerequisites

Run `../01-lab-setup/setup.sh` first so your `kind` cluster `ai-lab`, Prometheus, Grafana, model image, and cached model weights are ready.

## Start

```bash
chmod +x capstone.sh
./capstone.sh
```

To override the illustrative p95 target (default `6.0` seconds), pass `TARGET_P95_SECONDS=8.0 ./capstone.sh`.

## What you should see

When `./capstone.sh` finishes, you should see:

- `deployment "llm" successfully rolled out`
- KEDA installed or already present in namespace `keda`
- `servicemonitor.monitoring.coreos.com/llm`, `configmap/llm-inference-dashboard`, `prometheusrule.monitoring.coreos.com/llm-inference-alerts`, and `scaledobject.keda.sh/llm-autoscaler` applied
- Baseline load test output, a 6-user load spike with replica checks rising above `1`, and post-scale-out p95 latency compared against the target
- A `Capstone Run Summary` block printing peak replicas, ready replicas, post-scale p95 status, and alert state

## Check

Watch pods, autoscaler, and alert rules manually:

```bash
kubectl get deploy llm
kubectl get scaledobject llm-autoscaler
kubectl get prometheusrule -n monitoring llm-inference-alerts
```

Open Grafana in a separate terminal (username `admin`, dummy password `lab-admin`):

```bash
kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-grafana 3000:80
```

## Stop and clean up

```bash
kubectl delete -f scaledobject.yaml --ignore-not-found
kubectl delete -f alert-rule.yaml --ignore-not-found
kubectl delete -f servicemonitor.yaml --ignore-not-found
kubectl delete configmap llm-inference-dashboard -n monitoring --ignore-not-found
kubectl delete -f service.yaml -f deployment.yaml --ignore-not-found
```
