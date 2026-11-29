# 01-lab-setup: shop-demo and loadgen

The base lab of the course. Every later lab watches the same small app, so this folder starts just the app and
its traffic:

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo` | A small web shop API in Python (standard library only): products, a checkout that is sometimes slow or fails, a CPU-heavy report, and a `/metrics` page | `127.0.0.1:8000` |
| `loadgen` | A load generator: pretend shoppers sending about 5 requests per second to `shop-demo` | none (it only talks to `shop-demo` inside the lab network) |

Both containers join one network, `obs-lab`. Docker Compose prefixes it with the project name, which is the
folder name, so `docker network ls` lists it as `01-lab-setup_obs-lab`. Inside that network a service's name works
as a host name, which is why `loadgen` reaches the app at `http://shop-demo:8000`.

Lessons that use this folder:

1. [The Open-Source Observability Stack: A Beginner's Map](https://abhishekkothari.in/courses/open-source-observability-stack/observability-stack-overview.html)
2. [Set Up an Observability Lab with Docker Compose](https://abhishekkothari.in/courses/open-source-observability-stack/observability-lab-docker-compose.html)

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | Describes the two services, the `obs-lab` network and the `shop-logs` volume |
| `shop-demo/app.py` | The app. Both services run on the plain `python:3.12.8-slim` image, so there is nothing to build |
| `loadgen/loadgen.py` | The load generator |

`02-prometheus-alertmanager` and later labs, such as `07-pyroscope`, mount `shop-demo/` and `loadgen/` from this
folder too, so keep them here.

## Start

```sh
cd 01-lab-setup
docker compose up -d
```

The first start downloads the `python:3.12.8-slim` image, which takes a minute or so; later starts take seconds.
`loadgen` waits until `shop-demo` passes its health check, so it starts up to about 10 seconds after the app.

## Check that it works

```sh
docker compose ps
```

You should see two services, `shop-demo` and `loadgen`, with a STATUS of `Up`. Within about 10 seconds
`shop-demo` shows `Up ... (healthy)`, and its PORTS column shows `127.0.0.1:8000->8000/tcp`.

```sh
curl http://localhost:8000/health
```

You should see `{"status": "ok"}`.

```sh
curl -s http://localhost:8000/metrics | grep '^http_requests_total'
```

You should see one line per method, route and status code, for example
`http_requests_total{method="GET",route="/products",status="200"} 412`. Your numbers differ, and they grow each
time you run the command, because `loadgen` keeps sending requests.

```sh
docker compose logs -f shop-demo
```

You should see one JSON line per request, for example (one line, wrapped here):

```json
{"timestamp": "2026-11-26T09:15:02.481Z", "level": "info", "service": "shop-demo", "msg": "order confirmed",
 "method": "POST", "route": "/checkout", "path": "/checkout", "status": 200, "duration_ms": 143.2,
 "order_id": "ord-48213", "items": 2, "amount": 36.5}
```

Failed checkouts have `"level": "error"` and `"status": 500`. Press Ctrl+C to stop following the logs; the lab
keeps running. `docker compose logs loadgen` prints a summary line every 30 seconds.

## The app's routes

| Route | What it does |
| --- | --- |
| `GET /` | A short description of the app and its routes |
| `GET /health` | `{"status": "ok"}`, used by the Compose health check |
| `GET /products` | The product list; fast (5 to 30 ms) |
| `GET` or `POST /checkout` | A pretend order: an inventory lookup, then a payment. Usually 0.1 to 0.3 s; 5% take about 1 s and 3% fail with HTTP 500 |
| `GET /report` | A CPU-heavy sales report, roughly 0.1 s of pure computation |
| `GET /metrics` | Metrics in the Prometheus text format |

Any other path returns 404 and is counted under the route label `other`. Requests to `/health` and `/metrics`
are counted in the metrics but not logged.

The metrics are `http_requests_total` (counter: method, route, status), `http_request_duration_seconds`
(histogram: method, route), `http_requests_in_flight` (gauge), `shop_orders_total` (counter: result),
`shop_demo_info` (version) and `process_start_time_seconds`.

The logs go to standard output (what `docker compose logs` shows) and to `/var/log/shop-demo/shop-demo.log` in the
named volume `shop-logs`, where a log shipper can read them in a later lab.

## Settings

Change them in `docker-compose.yml`, then run `docker compose up -d` again to recreate the changed container.

| Variable | Service | Default | Meaning |
| --- | --- | --- | --- |
| `SLOW_CHECKOUT_RATE` | `shop-demo` | `0.05` | Share of checkouts that take about 1 second |
| `CHECKOUT_ERROR_RATE` | `shop-demo` | `0.03` | Share of checkouts that fail with HTTP 500 |
| `RATE` | `loadgen` | `5` | Requests per second |
| `SKIP_PATHS` | `loadgen` | none | Paths to leave out of the mix, comma-separated; `07-pyroscope` sets `/report` |

## Everyday commands

Run them in this folder, where Compose finds `docker-compose.yml`:

```sh
docker compose up -d              # start, or apply changes you made to docker-compose.yml
docker compose ps                 # list the containers; add -a to include stopped ones
docker compose logs -f shop-demo  # follow one service's output; Ctrl+C stops following, not the lab
docker compose restart shop-demo  # restart the same container: reloads app.py, ignores docker-compose.yml changes
```

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps the shop-logs volume
docker compose down -v   # the same, and also deletes the shop-logs volume (the log file)
```

## Troubleshooting

- **The port is already in use.** `docker compose up` fails with an error that port 8000 is already allocated or
  in use: another lab or program is listening on it. Stop the other lab with `docker compose down` in its folder,
  or find the program with `lsof -i :8000` (macOS, Linux). To keep that program running, change only the host
  side of the mapping in `docker-compose.yml`, for example to `"127.0.0.1:8080:8000"`, run `docker compose up -d`
  and use `http://localhost:8080`. `loadgen` keeps calling `shop-demo:8000`, the container's own port.
- **`docker compose ps` shows nothing, or `Cannot connect to the Docker daemon`.** Docker is not running: start
  Docker Desktop, or the Docker service on Linux.
- **`shop-demo` keeps restarting or stays `unhealthy`.** Read its error with `docker compose logs shop-demo`. For
  example, a word where a setting needs a number, such as `SLOW_CHECKOUT_RATE: "five"`, ends in
  `ValueError: could not convert string to float: 'five'`. Fix `docker-compose.yml`, then run `docker compose up -d`.
- **A container shows `Exited (137)` or `Restarting (137)` in `docker compose ps -a`.** Exit code 137 means the
  process was killed, usually because Docker ran out of memory. Check memory use with `docker stats --no-stream`,
  stop other labs, or give Docker more memory (Docker Desktop: Settings > Resources).
- **`curl` hangs or says connection refused.** Wait until `docker compose ps` shows `(healthy)`, and use
  `localhost`, not your machine's network address: the port is published on 127.0.0.1 only.
