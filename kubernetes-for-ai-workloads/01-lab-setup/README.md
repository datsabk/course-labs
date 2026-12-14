# 01 - AI Workloads Lab Setup (`kind`, Helm, Prometheus)

This lab builds the local Kubernetes sandbox used across the hands-on sections of **Kubernetes for AI Workloads**:

- A single-node `kind` cluster named `ai-lab` pinned to `kindest/node:v1.37.0`
- Prometheus and Grafana installed via `kube-prometheus-stack` chart `94.7.0` in namespace `monitoring`
- The `llama.cpp` CPU server image (`ghcr.io/ggml-org/llama.cpp:server-b13235`) pre-loaded into the cluster
- The quantized model `qwen2.5-0.5b-instruct-q4_k_m.gguf` (~491 MB) mounted read-only at `/models` inside the node

No cloud account or paid service is required.

## Files

- `kind-config.yaml` — single-node `kind` cluster config with `./models` mounted to `/models`
- `values-monitoring.yaml` — slim `kube-prometheus-stack` Helm values (Alertmanager disabled, dummy Grafana password `lab-admin`)
- `setup.sh` — runs every setup and verification step end to end

## Start the lab

Make sure Docker is running with at least 6–8 GB of memory and 6 CPUs assigned (5 CPUs minimum for the 3-replica labs later), and that `kind`, `kubectl`, `helm`, `curl` and `python3` are installed, then run:

```bash
chmod +x setup.sh
./setup.sh
```

Wait for Helm and the image pull to finish (typically 2–5 minutes on a first run).

## Ports

This lab does not expose ports on the host network. When you want to open Prometheus or Grafana in your browser, forward them on localhost only:

- **Grafana UI**: local port `3000` -> Service `monitoring-grafana` port `80`
- **Prometheus UI**: local port `9090` -> Service `monitoring-kube-prometheus-prometheus` port `9090`

```bash
# Grafana (username: admin, password: lab-admin)
kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-grafana 3000:80

# Prometheus (in a second terminal)
kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-kube-prometheus-prometheus 9090:9090
```

## Check it works

Run:

```bash
kubectl get nodes
kubectl get pods -n monitoring
kubectl get node ai-lab-control-plane -o jsonpath='{.status.allocatable.memory}{"\n"}'
docker exec ai-lab-control-plane ls -lh /models/qwen2.5-0.5b-instruct-q4_k_m.gguf
```

You should see:

- `ai-lab-control-plane` in status `Ready`
- The Prometheus (`prometheus-monitoring-kube-prometheus-prometheus-0`), Grafana (`monitoring-grafana-...`), operator, node-exporter, and kube-state-metrics pods in status `Running`
- The node's allocatable memory printed in kibibytes (for example, `7926324Ki` on an 8 GB Docker VM)
- `qwen2.5-0.5b-instruct-q4_k_m.gguf` listed at roughly 468M–491M

## Stop and clean up

When you finish the course (or want a fresh start), delete the cluster:

```bash
kind delete cluster --name ai-lab
```

To reclaim disk space from the downloaded model weights as well, from inside `01-lab-setup`, run:

```bash
[ -f kind-config.yaml ] && rm -rf ./models
```
