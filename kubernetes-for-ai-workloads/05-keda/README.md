# Lab 05: Autoscaling with KEDA

Install KEDA (Kubernetes Event-Driven Autoscaling) onto your local `kind` cluster using Helm, scrape `llama-server` metrics with Prometheus, autoscale the `llm` model server with a KEDA `ScaledObject`, and test scale to zero.

## Prerequisites

- The `ai-lab` `kind` cluster from `01-lab-setup/` is running with Prometheus and Grafana installed.
- The `llm` Deployment and Service from `03-rollouts/` are running (`kubectl rollout status deploy/llm`).
- `kubectl` and `helm` are installed and pointing at the `kind-ai-lab` context:

```bash
kubectl config current-context
```

## Ports used

- Inside the cluster, KEDA components use their default container ports:
  - `keda-operator`: port `8080`
  - `keda-operator-metrics-apiserver`: target port `6443` (exposed via Kubernetes Service port `443`)
  - `keda-admission-webhooks`: port `9443`
- Prometheus is queried inside the cluster on port `9090` (`http://monitoring-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090`).
- `ServiceMonitor` scrapes `svc/llm` on port `8080` (`/metrics`).
- For the load test, forward `svc/llm` port `8080` to `127.0.0.1` port `8080` on your laptop only (never bind to `0.0.0.0`).

## Start

1. Install KEDA (if you have not already done so):

```bash
chmod +x install-keda.sh load-test.sh
./install-keda.sh
```

2. Confirm your Prometheus Service name matches `scaledobject.yaml`:

```bash
kubectl get svc -n monitoring monitoring-kube-prometheus-prometheus
```

3. Apply the `ServiceMonitor` so Prometheus scrapes `llama-server` metrics, then apply the `ScaledObject`:

```bash
kubectl apply -f servicemonitor.yaml
kubectl apply -f scaledobject.yaml
```

4. In a second terminal, open a localhost port-forward to `svc/llm`:

```bash
kubectl port-forward --address 127.0.0.1 svc/llm 8080:8080
```

5. Back in this folder, send 6 concurrent users and 60 total requests with `load-test.sh` (which wraps `../04-load-test/load-test.sh`) so the load lasts long enough for Prometheus and the HPA to react:

```bash
./load-test.sh --users 6 --requests 60
```

## Check

First verify KEDA itself is healthy:

```bash
kubectl get pods -n keda
kubectl get apiservice v1beta1.external.metrics.k8s.io
```

When KEDA is installed properly, you should see three pods in the `Running` state with `1/1` ready (`keda-operator-...`, `keda-operator-metrics-apiserver-...`, and `keda-admission-webhooks-...`), and `AVAILABLE` reported as `True`.

Next verify the `ScaledObject` and the HPA created by KEDA:

```bash
kubectl get scaledobject
kubectl get hpa
kubectl get pods -l app=llm
```

Scale-out takes up to about 25 seconds to appear (a 10-second Prometheus scrape interval plus the HPA's 15-second sync period). During the load test, you should see `TARGETS` on the HPA climb above `2` (your per-replica threshold), `REPLICAS` rise from `1` towards the maximum of `3`, and new `llm-...` pods start and load the model.

## Scale to zero

Apply `scale-to-zero.yaml` (which updates `scaledobject/llm-autoscaler` in place with `minReplicaCount: 0` and `cooldownPeriod: 60`), wait for `deploy/llm` to scale down to `0/0`, and run `ask.sh` to wake it and time the first answer:

```bash
chmod +x ask.sh
kubectl apply -f scale-to-zero.yaml
kubectl get deploy llm -w
```

Once `kubectl get deploy llm` shows `0/0` under `READY`, press `Ctrl+C` and send a prompt:

```bash
./ask.sh hello
```

You should see `ask.sh` wake `deploy/llm`, wait for the pod to pass its readiness probe, stream the answer, and print both the pod wake time and total time to first answer. After `ask.sh` finishes, it removes the temporary `autoscaling.keda.sh/paused-replicas` annotation so KEDA scales `deploy/llm` back to `0/0` once the 60-second cooldown expires.

> **Note:** A bare Prometheus `ScaledObject` cannot wake a pod from zero on an incoming HTTP request because `llama-server`'s `/metrics` endpoint disappears when no pods are running. In production, place the KEDA HTTP Add-on (or a queue/gateway metric that stays alive at zero replicas) in front of the Service.

## Stop

Remove the autoscaler and `ServiceMonitor`:

```bash
kubectl delete -f scale-to-zero.yaml
kubectl delete -f servicemonitor.yaml
```

To remove KEDA completely when you are finished with the section:

```bash
helm uninstall keda -n keda
kubectl delete namespace keda
```
