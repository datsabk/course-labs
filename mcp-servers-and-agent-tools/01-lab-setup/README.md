# 01-lab-setup: the practice lab for every later lab

Lesson: [MCP Lab Setup: kind, Prometheus and a Local Model](https://abhishekkothari.in/free-courses/mcp-servers-and-agent-tools/mcp-lab-setup-kind-and-ollama.html)

One script sets up everything the course's MCP servers will talk to, all on your laptop: a kind cluster named `lab`
running a small demo app and Prometheus, a local model served by Ollama, and a Python virtual environment with the
official MCP SDK. It checks each piece before it moves on, and its last line tells you whether the model answered.

| File | What it is |
| --- | --- |
| `setup.sh` | The setup script: six stages, each checked (run it once, and again whenever you like) |
| `check.sh` | The checks alone: node ready, pods running, Prometheus scraping, MCP SDK importable, model answering. Changes nothing |
| `checks.py` | The Prometheus, model and port checks that the two scripts call (Python standard library only) |
| `kind-config.yaml` | The cluster: one node, `kindest/node:v1.37.0` pinned by digest, and Prometheus's nodePort 30090 published on `127.0.0.1:9090` |
| `demo-app.yaml` | Namespace `shop` with the Deployment `checkout` (two pods of `ghcr.io/stefanprodan/podinfo:6.17.0`) and its Service |
| `prometheus.yaml` | Namespace `monitoring` with `prom/prometheus:v3.16.0`, its config, a service account that may only read pods in `shop`, and a NodePort Service |
| `requirements.txt` | `mcp==2.3.0`, the MCP Python SDK, installed into `../.venv` |

## What you need

The tools in [the course labs README](../README.md#what-you-need): Docker (running, with at least 4 GB of memory),
kind, kubectl, Ollama, Python 3.10 or newer with `venv`, and curl. This lab was written for kind v0.33.0 (its
default node image runs Kubernetes v1.37.0, so use kubectl 1.36, 1.37 or 1.38), Ollama 0.40 and the MCP SDK 2.3.0.
`setup.sh` prints a warning if your kind is another version, because the pinned node image was built for v0.33.0.
The first run downloads several GB: the node image, two container images, the Python packages and, the largest, the
model `llama3.2:3b` (about 2 GB).

## Ports

Everything listens on 127.0.0.1, so only your own machine can reach it:

- **Port 9090:** Prometheus, at http://localhost:9090. kind maps the node's port 30090 (the Service's nodePort) to
  `127.0.0.1:9090` on your laptop. Nothing else may use port 9090 when the cluster is created.
- **Port 11434:** Ollama's API. Ollama binds 127.0.0.1 port 11434 by default.
- **The Kubernetes API server:** kind publishes it on 127.0.0.1 at a random free port. `kubectl cluster-info` shows it.

## Start

In this folder:

```sh
./setup.sh
```

If you see `permission denied`, the files lost their execute bit on the way to you: run `chmod +x setup.sh check.sh`
once, or start it as `bash setup.sh`. To use another model that supports tools, run `MODEL=<name> ./setup.sh`.

The first run takes several minutes, mostly downloads. You should see six stages, each starting with `==`
(trimmed here; kind also prints small icons):

```
== 1/6 tools
found docker, kind, kubectl, ollama, curl and Python 3.12.8

== 2/6 kind cluster lab
port 9090: free
Creating cluster "lab" ...
 ✓ Ensuring node image (kindest/node:v1.37.0)
 ✓ Waiting ≤ 2m0s for control-plane = Ready
 • Ready after 21s
Set kubectl context to "kind-lab"
Switched to context "kind-lab".
node/lab-control-plane condition met

== 3/6 demo app and Prometheus
namespace/shop created
deployment.apps/checkout created
...
service/prometheus created
deployment "checkout" successfully rolled out
deployment "prometheus" successfully rolled out

== 4/6 local model llama3.2:3b
pulling manifest
...
success

== 5/6 Python virtual environment /home/you/course-labs/mcp-servers-and-agent-tools/.venv
...
Successfully installed ... mcp-2.3.0 ...
```

Your Python version, path and timings will differ. Stage 6 runs `check.sh`; its output is below.

## Check

Run the checks on their own whenever you come back to the course (after a reboot, for example):

```sh
./check.sh
```

You should see (the model's time varies, and a small model sometimes answers with text instead of the tool call,
which still passes):

```
== check 1/4: node ready
node/lab-control-plane condition met
== check 2/4: demo app and Prometheus running and scraping
deployment "checkout" successfully rolled out
deployment "prometheus" successfully rolled out
prometheus: Prometheus Server is Ready.
prometheus: 3 of 3 targets up (job prometheus: 1, job shop-pods: 2)
== check 3/4: MCP SDK in /home/you/course-labs/mcp-servers-and-agent-tools/.venv
mcp 2.3.0 imports fine
== check 4/4: local model answering
model: asking llama3.2:3b a test question with one tool (the first answer can take a minute)
model: replied in 9 s with a tool call: list_nodes {}
All checks passed: node ready, Prometheus up, MCP SDK installed, llama3.2:3b answered the test prompt.
```

Then look at the pods yourself:

```sh
kubectl get pods -A
```

You should see every pod `Running` with all containers ready: two `checkout-…` pods in `shop`, one `prometheus-…`
pod in `monitoring`, and the cluster's own pods in `kube-system` and `local-path-storage`. To see what Prometheus
scrapes, ask its HTTP API for the `up` metric (1 means the last scrape worked):

```sh
curl -s 'http://localhost:9090/api/v1/query?query=up'
```

You should see JSON with `"status":"success"` and three results: `job` `prometheus` and two `shop-pods` targets,
each with the value `"1"`.

## Stop

Leave everything running while you work through the course. To stop the model using memory, do nothing: Ollama
unloads a model after 5 minutes without requests. When you have finished the course, remove it all:

```sh
kind delete cluster --name lab    # the cluster, the demo app and Prometheus
ollama rm llama3.2:3b             # the model (about 2 GB)
rm -rf ../.venv                   # the Python virtual environment
```

`kind delete cluster` prints `Deleting cluster "lab" ...` and removes the `kind-lab` context from your kubeconfig.
Run `./setup.sh` again to start over.

## If it goes wrong

- **`FAILED: Docker is installed but not running`:** start Docker Desktop (macOS, Windows) or the Docker service
  (Linux), check with `docker info`, and run `./setup.sh` again.
- **`FAILED: port 9090 is taken`:** another program, often a Prometheus from another course, listens on port 9090.
  Stop it (for a Docker Compose lab, `docker compose down` in its folder), then run `./setup.sh` again.
- **`FAILED: cluster lab has no Prometheus port`:** a cluster called `lab` from another course exists without this
  lab's port mapping. Delete it with `kind delete cluster --name lab` and run `./setup.sh` again.
- **Pods stay `ContainerCreating`, or show `ErrImagePull` or `ImagePullBackOff`:** the node cannot download an image.
  Check your internet connection, then look at the events with `kubectl -n shop describe pods` (or `-n monitoring`).
- **`FAILED: Ollama is not answering on port 11434`:** start the Ollama app, or run `ollama serve` in another
  terminal, and check it with `curl http://localhost:11434/api/version`.
- **The model check times out or is very slow:** close other heavy programs. The first answer after a pause is slow
  because the model loads into memory first.
- **`FAILED: could not create .../.venv`:** on Debian or Ubuntu, install `python3-venv` (`sudo apt install python3-venv`).
- **After a reboot `check.sh` fails at check 1:** start Docker, then run `docker start lab-control-plane` if the
  node container is stopped (`docker ps -a` shows it), and run `./check.sh` again. If it still fails, delete the
  cluster and run `./setup.sh` again.
