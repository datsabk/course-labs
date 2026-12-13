# 01-lab-setup: the incident practice ground

Lesson: [Incident Lab Setup: a Breakable App on kind](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/incident-lab-setup-kind-and-ollama.html)

This folder builds the lab every later folder uses, all on your laptop:

- a kind cluster called `incident-lab` (one node, Kubernetes v1.37.0, kind v0.33.0);
- the small shop app in namespace `shop`: `checkout`, `cart`, `payment` and a load generator, `loadgen`, that
  sends one checkout per second. All four run `shop/shop.py` in the pinned image `python:3.14.11-slim`;
- Prometheus v3.17.0 and Alertmanager in namespace `monitoring`, installed with Helm from the
  `prometheus-community/prometheus` chart 31.2.0 and the values in `monitoring-values.yaml`;
- the small model `llama3.2:3b` (about 2 GB), pulled once into Ollama on your machine.

You need Docker (give it at least 4 GB of memory), kind, kubectl, Helm 3 or newer, Ollama, curl and Python 3.10 or
newer. `../README.md` says where to get each. Start Docker and Ollama first.

## Ports

Everything listens on your own machine only (127.0.0.1; a port-forward also takes the IPv6 loopback `::1`), so
nothing is reachable from your network:

| Port | What | How |
| --- | --- | --- |
| 11434 | Ollama's API | Ollama's default |
| 9090 | Prometheus | `kubectl port-forward` (check.sh opens it for a few seconds) |
| 9093 | Alertmanager | `kubectl port-forward`, when you want to look |
| 8080 | the shop's checkout service | `kubectl port-forward`, when you want to look |
| random | the cluster's API server | chosen by kind |

## Start

```sh
./setup.sh
```

The script runs six stages, each starting with `== stage`: check the tools, create the cluster, deploy the shop app,
install Prometheus and Alertmanager, pull the model, run `check.sh`. The first run takes several minutes, mostly
downloads. It is safe to run again: it reuses the cluster, the Helm release and the model if they exist.
If you see `permission denied`, the scripts lost their execute bit: run `bash setup.sh`, or `chmod +x *.sh` once.

To use another model, pull it with `MODEL=<name> ./setup.sh`. Every later lab script reads the same `MODEL`
variable, with `llama3.2:3b` as the default.

## Check

```sh
./check.sh
```

It changes nothing. When the lab works, you should see four shop pods `Running`, then these lines (your pod names,
timing and the model's wording differ):

```text
shop: every pod is Running and ready
prometheus: port-forward on http://127.0.0.1:9090
prometheus: Prometheus Server is Ready.
prometheus: 4 of 4 shop targets up (cart, checkout, loadgen, payment)
prometheus: sends alerts to 1 Alertmanager
model: asking llama3.2:3b a test prompt (the first answer can take a minute)
model: llama3.2:3b replied in 8 s: The incident lab model is ready.
All checks passed: shop app Running, Prometheus answering on its port-forward, llama3.2:3b answered the test prompt.
```

A line starting with `FAILED:` names the piece to fix. If port 9090 is taken, run `PROM_PORT=19090 ./check.sh`.

To look around yourself, open a port-forward in a second terminal and leave it running (Ctrl+C stops it):

```sh
kubectl --context kind-incident-lab -n monitoring port-forward svc/prometheus-server 9090:80
kubectl --context kind-incident-lab -n monitoring port-forward svc/prometheus-alertmanager 9093:9093
kubectl --context kind-incident-lab -n shop port-forward svc/checkout 8080:8080
```

Then open http://localhost:9090 (Prometheus) or http://localhost:9093 (Alertmanager), or place an order with
`curl -X POST http://127.0.0.1:8080/checkout`, which answers with an order number and `"status": "paid"`
(about 1 in 20 is `"declined"`).

## The shop app

| Deployment | What it does | Settings |
| --- | --- | --- |
| `checkout` | takes an order: asks `cart` for the cart, then `payment` to charge it | `CART_URL`, `PAYMENT_URL`; exits at start-up if either is missing or not a URL |
| `cart` | returns the cart; loads a 40 MiB price cache at start-up | `CACHE_MB`; memory limit 128Mi |
| `payment` | approves a charge, or declines about 1 in 20 (no real payment) | `FAIL_PERCENT`, `DELAY_MS`: fault settings, both 0 (off) unless `../04-alerts/break.sh` sets them |
| `loadgen` | sends one `POST /checkout` per second | `CHECKOUT_URL` |

Each pod has one container, `app`, and serves `/metrics` on port 8080: `shop_http_requests_total` (by `path` and
`code`), `shop_http_request_duration_seconds` (a histogram) and, from `loadgen`, `shop_loadgen_requests_total` (by
`code`, or `error` when checkout did not answer). Prometheus adds the labels `namespace`, `pod` and `app`.

The emails, card number, token and API key in the shop's logs are fake values, planted so that you can watch a
redactor remove them.

## Reset after a fault

```sh
./reset.sh
```

It deletes the four shop Deployments and applies `shop/` again, so every change you made with `kubectl set`,
`kubectl edit` or `kubectl patch` is gone. You should see four `successfully rolled out` lines, then
`shop app reset`. Monitoring and the model are not touched.

## Stop and clean up

The lab can stay up between lessons. To stop it and free the memory when you are done with the course:

```sh
kind delete cluster --name incident-lab
ollama rm llama3.2:3b
```

`kind delete cluster` removes the cluster with the shop app and the monitoring. `ollama rm` frees the model's disk
space; skip it if another course uses the same model.
