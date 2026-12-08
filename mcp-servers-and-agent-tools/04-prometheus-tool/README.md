# 04-prometheus-tool: a guarded Prometheus query tool, a metric list, and a question for two servers

Lesson: [A Prometheus Query Tool for AI Agents via MCP](https://abhishekkothari.in/free-courses/mcp-servers-and-agent-tools/prometheus-mcp-tool-for-agents.html)

An MCP server that lets the local model ask the lab's Prometheus questions in PromQL, Prometheus's query language.
It has two read-only tools, an instant query and a range query, and a resource that lists the metrics Prometheus
really records, so the model does not invent names. Every query passes guards first: a window of at most 3 hours,
no range or offset inside the query longer than that, a step the server picks, a 10-second timeout, at most 10
series and at most 4,000 characters per result. Then one agent uses this server and the read-only kubectl server of
`03-kubectl-tool` together to answer "what changed at 10:42?".

| File | What it is |
| --- | --- |
| `server.py` | The MCP server `lab-prometheus`: `query_prometheus` (instant), `query_prometheus_range` (5 to 180 minutes, optionally `around` a UTC time such as `10:42`) and the resource `prometheus://metrics` |
| `agent.py` | The host and agent loop: starts `server.py`, attaches the metric list, prints the PromQL the model wrote; `--kubectl` also starts `../03-kubectl-tool/server.py` as `mcp-reader` |
| `loadgen.yaml` | Namespace `loadgen` with one pod that sends checkout about one request a second; every tenth goes to `/status/500`, which always answers 500 |
| `test_server.py` | `make test`: 13 tests (Python's `unittest`) with a fake Prometheus: endpoints, parameters, guards, sizes, the window maths, the metric list |
| `Makefile` | `make traffic`, `make test`, `make inspect` (the MCP Inspector 2.18.0), `make break`, `make fix` and `make clean` |

## What you need

`01-lab-setup` done and passing: run `../01-lab-setup/check.sh` and look for `All checks passed`. That gives you the
cluster `lab` with the context `kind-lab`, Prometheus on port 9090, Ollama with `llama3.2:3b`, and `../.venv` with
the MCP SDK 2.3.0. No extra Python packages: `server.py` talks to Prometheus with Python's standard library.
For `--kubectl`, `make break` and `make fix` you also need `03-kubectl-tool` set up: run `make setup` there (its
token lasts 4 hours). `make inspect` needs Node.js and a browser, as in `02-first-mcp-server`.

## Ports

- **Port 9090:** `server.py` calls the Prometheus HTTP API at `http://127.0.0.1:9090`, the port kind publishes on
  127.0.0.1 only. It calls four fixed GET endpoints and nothing else: `/api/v1/query`, `/api/v1/query_range`,
  `/api/v1/series` and `/api/v1/metadata`.
- **No port for the servers:** `server.py` and the kubectl server talk MCP over stdio, so they open no port.
- **Port 11434:** `agent.py` asks the model through Ollama's API on `127.0.0.1:11434`.
- **Ports 6274 and 6275:** the MCP Inspector, on 127.0.0.1 only, while `make inspect` runs.

## Start

In this folder, start the traffic, then wait a few minutes so the metrics have some history:

```sh
make traffic
```

You should see:

```
namespace/loadgen created
deployment.apps/loadgen created
deployment "loadgen" successfully rolled out
```

Check that Prometheus now counts errors (`status="500"` appears only after the first 500):

```sh
curl -s 'http://localhost:9090/api/v1/query?query=http_requests_total'
```

You should see JSON with `"status":"success"` and, for each checkout pod, one series with `"status":"200"` and one
with `"status":"500"`.

## Ask about the error rate

```sh
. ../.venv/bin/activate
python agent.py "What is the error rate of the checkout service over the last 15 minutes?"
```

You should see the PromQL the model wrote, the tool's result and an answer with a number. For example (the PromQL
and the wording vary, and your number differs a little):

```
agent: started the prometheus server over stdio; its tools: query_prometheus, query_prometheus_range
agent: attached prometheus://metrics as background: # Metrics Prometheus records for the checkout pods (54 metrics)
agent: asking llama3.2:3b: What is the error rate of the checkout service over the last 15 minutes?
agent: the model wrote PromQL for query_prometheus: sum(rate(http_requests_total{app="checkout",status=~"5.."}[15m])) / sum(rate(http_requests_total{app="checkout"}[15m]))
agent: query_prometheus returned: {"result_type": "vector", "series": [{"labels": {}, "value": "0.07143"}]}
answer: Over the last 15 minutes about 7.1% of checkout's requests failed with a 5xx status.
```

Why about 7% and not 10%? The load generator sends one request a second and one in ten fails, but the kubelet's
readiness and liveness probes also call each pod every 10 seconds, and they succeed: 0.1 errors out of about 1.4
requests a second.

## Ask what changed

This part uses both servers. `make break` prints the time in UTC, runs `../03-kubectl-tool/break-app.sh` (a rollout
with the bad setting `--port=98980`) and prints the question to ask. Ignore the question `break-app.sh` itself
suggests: here you ask the one on the last line.

```sh
make break
python agent.py --kubectl "What changed at 10:42 UTC?"    # use the time make break printed
make fix
```

You should see calls to `get_recent_events` and to `query_prometheus_range` with `around` set to your time, then
an answer that names the rollout of checkout, the new pod that keeps crashing, its target being down (`up` is 0)
and an error rate that stayed about the same, because the two old pods still serve the requests. Answers vary a
lot with a small model: ask again if it calls only one server's tools.

## Check

Run the automated tests (no model, cluster or network needed). You should see 13 lines ending in `... ok`, then
`Ran 13 tests in ...` and `OK`:

```sh
make test
```

`python agent.py --list` prints both tools with their input schemas (`minutes` runs from 5 to 180, `around` has
an `HH:MM` pattern, `query` has `"maxLength": 500`) and then the whole metric list. You should see lines such as
(trimmed; the count and the Go runtime metrics differ):

```
# Metrics Prometheus records for the checkout pods (54 metrics)
Every series has these labels: app="checkout", instance, job="shop-pods", namespace="shop", pod. Other labels are listed with each metric.
...
http_request_duration_seconds (histogram; labels: le, method, path, status): Seconds spent serving HTTP requests.
http_requests_total (counter; labels: status): The total number of HTTP requests.
...
up (gauge): 1 if the last scrape of this target worked, 0 if it failed.
```

`make inspect` opens the server in the MCP Inspector. Try `query_prometheus` with `rate(http_requests_total[30d])`:
you should see a tool error saying the range reaches back more than 180 minutes, and Prometheus never sees it.

## Stop

Nothing else keeps running: `agent.py` stops the servers when it exits. Run `make fix` if you ran `make break`.
Stop the traffic with `make clean`, which deletes the namespace `loadgen`. Without traffic, only the probes call
checkout, and they succeed, so once 15 minutes pass with no failed request the error rate over 15 minutes is 0.

## If it goes wrong

- **`FAILED: could not read prometheus://metrics` or `no answer from Prometheus at http://127.0.0.1:9090`:**
  Prometheus is not reachable. Run `../01-lab-setup/check.sh`.
- **The result says `No series matched`:** the model used a metric or label that is not in the list, or the
  traffic is not running (`kubectl --context kind-lab -n loadgen get pods`). Ask again, or run `make traffic`.
- **`more than 10 series matched` or `the result is ... characters`:** the guard refused a big answer. A good model
  retries with `sum(...)`; a small one may give up. Ask again, or ask for a shorter window.
- **`FAILED: no read-only kubeconfig at ...`:** run `make setup` in `../03-kubectl-tool`.
- **A kubectl tool returns `ERROR: ... You must be logged in to the server`:** that token expired. Run `make setup`
  in `../03-kubectl-tool` again.
- **`agent: no final answer after 8 model replies`:** the model kept calling tools. Ask again.
- **`ModuleNotFoundError: No module named 'mcp'`:** run `. ../.venv/bin/activate`, or `../01-lab-setup/setup.sh`.
