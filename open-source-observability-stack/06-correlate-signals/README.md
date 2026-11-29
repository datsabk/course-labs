# 06-correlate-signals: metrics, logs and traces linked by trace_id

The lab of lesson 19 (Correlate Metrics, Logs and Traces in One Workflow). One traced app sends each signal to its
own store, and Grafana reads all three stores and links them by the request's `trace_id`:

```
shop-demo-otel --spans---> otel-collector -> jaeger (port 16686)        \
               --metrics-> prometheus (port 9090), with exemplars        > grafana (port 3000)
               --logs----> filebeat -> logstash -> elasticsearch (9200) /
```

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo-otel` | Lesson 14's traced shop, plus a Prometheus endpoint whose latency histogram carries a `trace_id` exemplar, plus a copy of each JSON log line in the `shop-logs` volume | `127.0.0.1:8001` (the shop), `127.0.0.1:9464` (its metrics) |
| `loadgen` | Pretend shoppers, about 5 requests per second | none |
| `otel-collector` | Collector contrib `0.166.0`: OTLP in, Jaeger out | port 4317 inside the lab network only |
| `jaeger` | Jaeger `2.23.0` all-in-one, traces in memory | `127.0.0.1:16686` (UI and the API Grafana reads) |
| `prometheus` | Prometheus `v3.16.0` with `--enable-feature=exemplar-storage`, scraping the app every 15 seconds | `127.0.0.1:9090` |
| `filebeat`, `logstash` | Filebeat and Logstash `9.5.7` with lesson 17's config and pipeline from `../05-elk` | port 5044 inside the lab network only |
| `elasticsearch` | Elasticsearch `9.5.7`, one node, security off, daily `shop-logs-*` indices | `127.0.0.1:9200` |
| `grafana` | Grafana OSS `13.3.2` with three provisioned data sources and the **Shop Correlations** dashboard | `127.0.0.1:3000` |

The lab reuses code and config from other folders, mounted read-only, so keep the whole `course-labs` folder
together: `../04-otel-collector-jaeger/app` (the shop), `../01-lab-setup/loadgen` and `../05-elk` (Filebeat and
Logstash).

The lesson: https://abhishekkothari.in/courses/open-source-observability-stack/correlate-metrics-logs-and-traces.html

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The nine services, the `obs-lab` network and five volumes |
| `app/shop_metrics.py` | Imports lesson 14's `app.py`, adds `http_requests_total` and the histogram `http_request_duration_seconds` (labels `method`, `route`, plus `status` on the counter) on port 9464, with the request's `trace_id` as an exemplar, then starts the shop |
| `app/requirements.txt`, `app/Dockerfile` | Lesson 14's pinned packages plus `prometheus-client==0.26.0`; the image holds no code |
| `otel-collector/config.yaml` | One traces pipeline: `otlp` receiver, `memory_limiter` and `batch`, `otlp_grpc/jaeger` exporter |
| `prometheus/prometheus.yml` | Scrapes Prometheus itself and `shop-demo-otel:9464`, adding the label `service="shop-demo-otel"` |
| `grafana/provisioning/datasources/datasources.yml` | Data sources `Prometheus` (exemplars link to Jaeger), `Jaeger` and `Elasticsearch` (a data link on the `trace_id` field to Jaeger) |
| `grafana/provisioning/dashboards/dashboards.yml` | Loads every JSON file in `/etc/grafana/dashboards` |
| `dashboards/shop-correlate.json` | **Shop Correlations**: checkout p95 latency with exemplars on, and checkout requests per second by status |

## Start

Stop the other labs first (`docker compose down` in their folders; in `04-otel-collector-jaeger`, use
`docker compose --profile app down`). Give Docker 6 to 8 GB of memory. Then:

```sh
cd 06-correlate-signals
docker compose up -d
```

The first start builds the app's image (pip downloads Flask, OpenTelemetry and prometheus-client) and downloads
the other images, which takes a few minutes. Compose waits for Elasticsearch to be healthy before it starts
Logstash.

## Check that it works

```sh
docker compose ps
```

You should see nine services with a STATUS of `Up`, and `shop-demo-otel`, `prometheus` and `elasticsearch` marked
`(healthy)` within about a minute.

```sh
curl -s localhost:8001/checkout
docker compose logs shop-demo-otel | grep trace_id | tail -1
```

`curl` prints an order such as `{"status": "confirmed", "order_id": "ord-48213", "items": 2, "amount": 36.5}`. The
second command prints the newest JSON log line, after a `shop-demo-otel-1  |` prefix, with a 32-character
`"trace_id"` and a 16-character `"span_id"`. It may belong to a `loadgen` request rather than yours.

```sh
curl -s -H 'Accept: application/openmetrics-text' localhost:9464/metrics | grep trace_id
```

You should see `http_request_duration_seconds_bucket` lines that end in an exemplar:
`# {trace_id="..."}`, the request's duration in seconds and a Unix timestamp. Without the `Accept` header the app
answers in the classic text format, which has no exemplars.

Then open http://localhost:9090/targets: the `shop-demo-otel` target should be **UP**. And
`curl -s 'localhost:9200/_cat/indices/shop-logs-*?v&h=health,index,docs.count'` should show a growing document
count about a minute after the start.

## Follow one request across the three signals (lesson 19)

1. Open http://localhost:3000 and sign in with the dummy login `admin` / `admin` (pick any new password; it is kept
   only in the `grafana-data` volume). **Connections** > **Data sources** lists `Prometheus` (default), `Jaeger`
   and `Elasticsearch`, read-only because they come from the provisioning file.
2. **Trace by ID.** Copy the `trace_id` value from the log line above. Open **Explore**, pick the `Jaeger` data
   source, set **Query type** to **TraceID**, paste the ID into **Trace ID** and run the query (Shift+Enter).
   You should see that request's trace: `GET /checkout` with `inventory.lookup`, `SELECT` and `payment.charge`
   for a checkout, or a single span for other routes.
3. **A latency spike.** Make half of all checkouts slow:

   ```sh
   SLOW_CHECKOUT_RATE=0.5 docker compose up -d shop-demo-otel
   ```

   Compose recreates only `shop-demo-otel`. Open **Dashboards** > **Shop Correlations**. Within about two minutes
   the p95 line climbs well above 1 second, and exemplar markers appear near 1 second. Hover one marker: the
   tooltip shows its `trace_id` and a **Query with Jaeger** button, which opens that trace in Explore.
   `payment.charge` should fill most of it.
4. **That trace's logs.** In Explore, pick the `Elasticsearch` data source, choose the **Logs** query type and
   search `trace_id:"<the ID>"` (Lucene syntax, with your ID). You should see that request's log line, for
   example `order confirmed` with a `duration_ms` above 800. Open the line's details: the `trace_id` field has a
   **View trace in Jaeger** link that leads back to the same trace.
5. **Back to normal.** `docker compose up -d shop-demo-otel` sets `SLOW_CHECKOUT_RATE` back to 0.05.

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps the volumes
docker compose down -v   # the same, and also deletes the metrics, log indices, Filebeat's registry and Grafana's database
```

Jaeger keeps traces in memory, so any `down` empties it.

## Troubleshooting

- **The port is already in use.** Port 3000, 8001, 9090, 9200, 9464 or 16686 is taken, usually by another lab: run
  `docker compose down` there (`--profile app down` in `04-otel-collector-jaeger`). Otherwise find the program
  with `lsof -i :3000` (macOS, Linux).
- **`shop-demo-otel` keeps restarting with `ModuleNotFoundError: No module named 'app'`.** The
  `../04-otel-collector-jaeger/app` folder is missing or was moved: keep the cloned folder as it is.
- **`elasticsearch` shows `Exited (137)` or keeps restarting.** It ran out of memory. Stop the other labs, give
  Docker more memory (Docker Desktop: Settings > Resources) and run `docker compose up -d` again.
- **No markers on the latency panel.** Check each hop. The app: the `curl ... | grep trace_id` above prints
  exemplar lines. Prometheus: `curl -s localhost:9090/api/v1/status/flags | grep -o '"enable-feature":"[^"]*"'`
  shows `exemplar-storage`, and
  `curl -s 'localhost:9090/api/v1/query_exemplars?query=http_request_duration_seconds_bucket'` returns `trace_id`
  values. Grafana: the panel's query has the **Exemplars** switch on (it is on in the provisioned dashboard).
- **The Jaeger query finds no trace.** Wait 10 seconds: the SDK sends spans in batches every 5 seconds. Jaeger
  forgets every trace when it restarts, so an ID from before a `docker compose down` is gone.
- **The Elasticsearch search shows nothing.** Widen Explore's time picker: logs are searched only inside it. Check
  that `shop-logs-*` exists with the `_cat/indices` command above; if not, read `docker compose logs filebeat` and
  `docker compose logs logstash` as in `../05-elk/README.md`.
- **Times look hours off.** The app writes UTC with a `Z`; Grafana shows times in your browser's time zone.
