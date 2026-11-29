# 04-otel-collector-jaeger: the OpenTelemetry Collector and Jaeger

The lab of the course's OpenTelemetry Collector and Jaeger section (lessons 12 to 15). Lesson 12 starts the first
two services below, and lesson 14 adds the third:

| Service | What it is | Port |
| --- | --- | --- |
| `otel-collector` | The OpenTelemetry Collector, contrib distribution `0.166.0`: receives OTLP, batches it and exports traces to Jaeger | `127.0.0.1:4317` (OTLP gRPC), `127.0.0.1:4318` (OTLP HTTP), `127.0.0.1:13133` (health check) |
| `jaeger` | Jaeger `2.23.0` all-in-one: stores traces in memory and serves the search UI | `127.0.0.1:16686` (UI); it receives OTLP on port 4317 inside the lab network only |
| `shop-demo-otel` | From lesson 14: `shop-demo` with OpenTelemetry tracing, built from `app/`. It is in the `app` profile, so it starts only when you name it | `127.0.0.1:8001` (the shop's API) |

Lesson 13 extends the Collector's pipelines and sends a test span with `send-test-span.sh`. Lesson 14 adds
`shop-demo-otel`, an instrumented copy of `shop-demo`. Lesson 15 sends it traffic with `generate-traffic.sh` and
searches the traces in Jaeger.

The lessons are listed at https://abhishekkothari.in/courses/open-source-observability-stack/index.html

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The services and the `obs-lab` network: `otel-collector` and `jaeger`, plus `shop-demo-otel` in the `app` profile |
| `otel-collector/config.yaml` | The Collector's configuration: `health_check` extension, `otlp` receiver, `batch` processor and `otlp_grpc/jaeger` exporter in one `traces` pipeline. Lesson 13 has you edit it |
| `otel-collector/config.finished.yaml` | The file after lesson 13's edits: `memory_limiter`, `resource`, `attributes` and `batch` processors, the `debug` exporter next to Jaeger, and a `metrics` pipeline. The Collector does not read it: compare, or copy it over `config.yaml` |
| `send-test-span.sh` | Sends one test span to the Collector over OTLP/HTTP on port 4318 (`bash send-test-span.sh`) |
| `generate-traffic.sh` | Lesson 15: sends 200 checkouts, 100 product lists and 5 reports to port 8001 (`./generate-traffic.sh`) |
| `app/app.py` | `shop-demo-otel`: the shop from `01-lab-setup` on Flask, with two manual spans in `checkout()` (`inventory.lookup`, `payment.charge`) and a SQLite inventory table |
| `app/telemetry.py` | The OpenTelemetry setup: resource with `service.name`, tracer provider, batch span processor, OTLP gRPC exporter, and the Flask and sqlite3 instrumentation |
| `app/requirements.txt` | Flask and the OpenTelemetry packages, each pinned |
| `app/Dockerfile` | Builds the image: `python:3.12.8-slim` plus `requirements.txt` |

The `otel-collector` folder is mounted read-only over `/etc/otelcol-contrib`, where the image looks for
`config.yaml`. After you edit it, run `docker compose restart otel-collector`: the Collector reads its
configuration only when it starts.

## Start

Stop the previous lab first (`docker compose down` in its folder), then:

```sh
cd 04-otel-collector-jaeger
docker compose up -d
```

The first start downloads two images, which takes a minute or so.

## Check that it works

```sh
docker compose ps
```

You should see two services, `jaeger` and `otel-collector`, with a STATUS of `Up`. The PORTS column lists 4317,
4318 and 13133 for `otel-collector` and 16686 for `jaeger`, all on `127.0.0.1`.

```sh
curl -s localhost:13133
```

You should see one line of JSON from the Collector's `health_check` extension, with your own times:

```
{"status":"Server available","upSince":"2026-11-26T10:15:02.481934127Z","uptime":"21.312345678s"}
```

`"Server not available"` means the Collector is still starting or shutting down. No output at all means nothing
answers on port 13133: check `docker compose ps` and the logs below.

```sh
docker compose logs otel-collector | tail
```

Among the last lines you should see `Starting GRPC server` and `Starting HTTP server` (the OTLP receiver on ports
4317 and 4318), `Health Check state change` with `"status": "ready"`, and finally
`Everything is ready. Begin running and processing data.`

Then open http://localhost:16686: you should see Jaeger's search page. It has no traces from an app yet.

## Lesson 13: pipelines, processors and the debug exporter

Edit `otel-collector/config.yaml` as the lesson shows, or take the finished file:

```sh
cp otel-collector/config.finished.yaml otel-collector/config.yaml
docker compose restart otel-collector
docker compose logs -f otel-collector
```

You should see the same startup lines as above, plus `Memory limiter configured` with `limit_mib` 400, and no
line starting with `Error:`. Leave the logs running (Ctrl+C stops following) and, in a second terminal in this
folder, send a test span:

```sh
bash send-test-span.sh
```

It prints `HTTP 200: the Collector accepted span "test-span" in trace ...` with a random trace ID. The logs
should show a `Traces` line with `"resource spans": 1, "spans": 1`, then the debug exporter's fields:
`deployment.environment.name: Str(lab)` (added by the `resource` processor) and `http.route: Str(/checkout)`
without `user.email` (deleted by the `attributes` processor). The traces pipeline fans out, so the span is in
Jaeger too: reload http://localhost:16686, pick `pipeline-test` under Service and search.

To check a config without restarting the running Collector, validate it in a throwaway container. It prints
nothing when the file is valid, and the same `Error:` line as the logs when it is not:

```sh
docker compose run --rm otel-collector validate --config=/etc/otelcol-contrib/config.yaml
```

## Lesson 14: the instrumented app, shop-demo-otel

Lesson 14 reads the app's spans in the Collector's debug output, which lesson 13 adds. If you skipped lesson 13,
copy the finished file and restart the Collector first:

```sh
cp otel-collector/config.finished.yaml otel-collector/config.yaml
docker compose restart otel-collector
```

Build and start the app. Naming the service starts it despite the `app` profile, plus the Collector and Jaeger:

```sh
docker compose up -d --build shop-demo-otel
docker compose ps shop-demo-otel
```

The first build downloads Flask and the OpenTelemetry packages, which takes a minute or two. You should see
`shop-demo-otel` with a STATUS of `Up` and, within about 20 seconds, `(healthy)`, on port `127.0.0.1:8001`.
A pip error during the build usually means Docker cannot reach the internet.

Place an order, wait about 5 seconds for the SDK's next batch, then look for its spans:

```sh
curl -s localhost:8001/checkout
docker compose logs otel-collector | grep -i 'checkout'
docker compose logs otel-collector | grep -E 'Trace ID|Name +:'
```

`curl` prints the order, for example `{"status": "confirmed", "order_id": "ord-48213", "items": 2, "amount": 36.5}`.
In the Collector's logs you should see `Name           : GET /checkout` and `-> http.route: Str(/checkout)`, and
the second `grep` lists four spans with the same trace ID: `SELECT`, `inventory.lookup`, `payment.charge` and
`GET /checkout`. Jaeger shows the same trace under the service `shop-demo-otel`.

To see an error recorded on a span, raise the error rate, place orders until one prints `"status": "failed"`,
then search for the error text. Run `docker compose up -d shop-demo-otel` afterwards to go back to 3%.

```sh
CHECKOUT_ERROR_RATE=0.5 docker compose up -d shop-demo-otel
curl -s localhost:8001/checkout
docker compose logs otel-collector | grep -i 'timed out'
```

You should see `Status message : PaymentError: payment provider timed out` on the `payment.charge` span and
`-> exception.message: Str(payment provider timed out)` from its `exception` event.

The app's own JSON log lines carry the same IDs: `docker compose logs shop-demo-otel` shows `trace_id` and
`span_id` on every request line. After editing `app/app.py` or `app/telemetry.py`, run
`docker compose up -d --build shop-demo-otel` again: the code is copied into the image when it is built.

## Lesson 15: search traces in Jaeger

Jaeger keeps traces in memory, so start the app (it brings up the Collector and Jaeger too) and send traffic:

```sh
docker compose up -d --build shop-demo-otel
./generate-traffic.sh
```

After 20 to 30 seconds you should see `Done: 305 requests, 200 of them GET /checkout;` and a random failure
count (about 3% of checkouts). Wait 10 seconds and open http://localhost:16686.

1. Service `shop-demo-otel`, Span Name `GET /checkout`, Min Duration `500ms`, **Find Traces**: you should see
   about ten traces of about 1 second, each with `4 Spans`.
2. Sort **Longest First** and open the top trace: `payment.charge` is the long bar, about 1 second.
3. Clear Min Duration, type `error=true` under Attributes: each result shows `2 Errors`.
4. **System Architecture** shows `No service dependencies found.`: this lab has only one service.

## Stop and clean up

```sh
docker compose --profile app down
```

This removes the containers, including `shop-demo-otel`, and the network. A plain `docker compose down` leaves
`shop-demo-otel` running, because it skips services whose profile is not active. Jaeger's traces live in memory,
so there are no volumes to delete.

## Troubleshooting

- **The port is already in use.** Port 4317, 4318, 13133 or 16686 is taken, usually by another lab or a local
  Collector or Jaeger: run `docker compose down` there. Otherwise find the program with `lsof -i :4317` (macOS,
  Linux).
- **`otel-collector` keeps restarting.** `docker compose logs otel-collector` names the section and component at
  fault, usually a YAML indent or a misspelt name. Fix `otel-collector/config.yaml`, then
  `docker compose restart otel-collector`.
- **The logs end with `references exporter "debg" which is not configured`.** A name in a pipeline's list does
  not match any component defined above it. `unknown type: "debg"` instead means the misspelling is in the
  definition itself. Fix the spelling, then `docker compose restart otel-collector`.
- **`send-test-span.sh` says it could not reach the Collector.** `otel-collector` is not `Up`, usually because of a
  config error: read `docker compose logs otel-collector`.
- **The span is accepted but no `Traces` line appears.** `debug` is defined under `exporters` but not listed in the
  traces pipeline's `exporters`. A component that `service` does not use never starts.
- **`curl` prints nothing, but the container is `Up`.** The `health_check` endpoint in `config.yaml` must be
  `0.0.0.0:13133`. With `localhost:13133` it answers only inside the container.
- **The Jaeger page does not load.** Check that `jaeger` is `Up` in `docker compose ps`, then read
  `docker compose logs jaeger`.
- **`curl localhost:8001` fails.** Run `docker compose ps shop-demo-otel`. If it is missing, start it with
  `docker compose up -d --build shop-demo-otel`; if it keeps restarting, `docker compose logs shop-demo-otel`
  shows the Python error. Port 8001 already in use means another program holds it.
- **The `grep` for `checkout` prints nothing.** Wait 5 seconds and try again: the SDK sends spans in batches. Still
  nothing? Either the Collector has no `debug` exporter (copy `config.finished.yaml`, see lesson 14 above), or the
  app cannot reach it, and `docker compose logs shop-demo-otel` shows warnings that begin
  `Transient error StatusCode.UNAVAILABLE encountered while exporting traces`. Without `OTEL_EXPORTER_OTLP_ENDPOINT`
  in `docker-compose.yml`, the app sends to `localhost:4317`, which inside its container is itself.
- **`generate-traffic.sh` says `Permission denied`, or Jaeger finds nothing.** Run `chmod +x generate-traffic.sh`
  once; for `does not answer`, start the app first. In Jaeger, wait 10 seconds and check the Lookback. A restarted
  Jaeger is empty, and only about 5% of checkouts are slow: run the script again.
