# Kubernetes for AI Workloads: labs

Hands-on companion labs for the free **Kubernetes for AI Workloads** course on abhishekkothari.in. You run a small language model on a local `kind` cluster, test rollouts and load, autoscale it with KEDA (including scale to zero), and monitor inference latency and throughput with Prometheus and Grafana.

## What you need

Everything runs locally on your machine with no cloud account and no paid service. You need a terminal, `git`, and these tools:

| Tool | Check command |
| --- | --- |
| Git | `git --version` |
| Docker | `docker info` |
| kind | `kind version` |
| kubectl | `kubectl version --client` |
| Helm | `helm version` |
| curl | `curl --version` |
| Python 3 | `python3 --version` |

Give Docker enough memory (at least 6–8 GB recommended) and free disk space so a small model image and weights fit comfortably alongside Prometheus and Grafana.

## Getting the labs

```bash
git clone https://github.com/datsabk/course-labs.git
cd course-labs/kubernetes-for-ai-workloads
```

## Lab folders

Each folder holds the manifests, Helm values, scripts, and README for one stage of the course:

| Folder | What you build | Lessons |
| --- | --- | --- |
| `01-lab-setup/` | Local `kind` cluster with Prometheus, Grafana, pre-pulled model server image, and resource checks | `ai-workloads-lab-setup-kind` |
| `02-serve-model/` | Model server Deployment with a weights volume, resource requests/limits, readiness probe, and Service | `serve-a-small-llm-on-kind` |
| `03-rollouts/` | Startup, readiness, and liveness probes with safe rolling updates and rollback | `probes-and-rollouts-for-model-servers` |
| `04-load-test/` | Load-testing scripts to measure time to first token, total latency, tokens/s, and errors | `load-test-an-llm-endpoint` |
| `05-keda/` | KEDA Helm install, `ScaledObject` on request rate/queue depth, cooldown tuning, and scale to zero | `what-is-keda`, `autoscale-a-model-server-with-keda`, `scale-to-zero-for-ai-inference` |
| `06-dashboards/` | Prometheus scrape config, Grafana inference latency dashboard, replica panels, and latency alert | `inference-latency-dashboards-in-grafana` |
| `07-capstone/` | End-to-end production-style LLM service with probes, KEDA autoscaling, dashboards, and runbook template | `capstone-production-ready-llm-on-kubernetes` |

## How the labs work

Move into a lab's folder and follow its own `README.md`. Each lab README explains:

1. How to start or apply the lab resources (for example, `kubectl apply -f ...`, `helm upgrade --install ...`, or running the lab's setup script such as `./setup.sh` or `./install-keda.sh`).
2. What you should see to confirm everything works.
3. How to stop it and clean up (for example, `kubectl delete -f ...`, `helm uninstall ...`, or `kind delete cluster --name ...`).

Every published port binds to `127.0.0.1` only, and every password or token used in the labs is a dummy placeholder for local testing.
