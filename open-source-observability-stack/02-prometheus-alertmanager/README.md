# 02-prometheus-alertmanager: Prometheus, Alertmanager and a webhook receiver

The lab of the course's Prometheus and Alertmanager section (lessons 3 to 8). It starts six services:

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo` | The demo shop from `01-lab-setup`, with its `/metrics` page | `127.0.0.1:8000` |
| `loadgen` | Pretend shoppers, about 5 requests per second | none (it only talks to `shop-demo` inside the lab network) |
| `node-exporter` | node_exporter `v1.13.1`: host metrics (CPU, memory, load, disks, network) as a `/metrics` page | `127.0.0.1:9100` |
| `prometheus` | Prometheus `v3.16.0`: scrapes, stores samples, answers queries, evaluates rules, web UI | `127.0.0.1:9090` |
| `alertmanager` | Alertmanager `v0.35.1`: routes, groups and silences alerts, web UI | `127.0.0.1:9093` |
| `webhook` | A small Python receiver that prints every notification Alertmanager sends | none (port 5001 inside the lab network) |

`shop-demo` and `loadgen` run the code in `../01-lab-setup/shop-demo` and `../01-lab-setup/loadgen`, mounted
read-only, so keep the whole `course-labs` folder together. Stop the `01-lab-setup` lab first (`docker compose down`
in that folder): both labs publish port 8000.

Some services run before Prometheus uses them: lessons switch them on in `prometheus/prometheus.yml`, with the
`node-exporter` job (lesson 4), `rule_files` (lesson 7) and the `alerting` block (lesson 8). `node-exporter` runs in a
container with no extra flags, so its CPU, memory and load figures describe the Linux machine Docker runs on (on
macOS and Windows, Docker Desktop's virtual machine), and its disk and network figures describe the container.

The lessons are listed at https://abhishekkothari.in/courses/open-source-observability-stack/index.html

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The six services, the `obs-lab` network and the `prometheus-data` and `alertmanager-data` volumes; the app's container is named `shop-demo` |
| `prometheus/prometheus.yml` | Scrape every 15 seconds: Prometheus itself and `shop-demo` (lessons 4, 7 and 8 add to it) |
| `prometheus/rules.yml` | Two recording rules and the `ShopDemoDown` alerting rule (lesson 7) |
| `alertmanager/alertmanager.yml` | The route tree, three receivers (all sending to `webhook`) and one inhibit rule (lesson 8) |
| `webhook/webhook.py` | The receiver: prints a summary line and the JSON body of each notification |

The `prometheus` and `alertmanager` folders are mounted read-only at `/etc/prometheus` and `/etc/alertmanager`.
Stored samples (`prometheus-data`) and silences (`alertmanager-data`) survive `docker compose down`. Both servers
reload an edited config without a restart (Prometheus because it starts with `--web.enable-lifecycle`):

```sh
curl -X POST localhost:9090/-/reload   # Prometheus
curl -X POST localhost:9093/-/reload   # Alertmanager
```

## Start

```sh
cd 02-prometheus-alertmanager
docker compose up -d
```

The first start downloads the images, which takes a minute or so.

## Check that it works

```sh
docker compose ps
```

You should see six services with a STATUS of `Up`. Within about 20 seconds `shop-demo`, `prometheus` and
`alertmanager` show `(healthy)`, and the PORTS column shows `127.0.0.1:8000->8000/tcp`, `127.0.0.1:9100->9100/tcp`,
`127.0.0.1:9090->9090/tcp` and `127.0.0.1:9093->9093/tcp`.

`curl localhost:9090/-/ready` answers `Prometheus Server is Ready.` (`Service Unavailable` while it starts). On
http://localhost:9090/targets (**Status** > **Target health**) you should see `prometheus` and `shop-demo`, each with
`1 / 1 up` and an **UP** badge. The `shop-demo` endpoint is `http://shop-demo:8000/metrics`, with the labels
`instance="shop-demo:8000"` and `job="shop-demo"`. On the **Query** page (http://localhost:9090/query), `up` returns:

```
up{instance="localhost:9090", job="prometheus"}   1
up{instance="shop-demo:8000", job="shop-demo"}    1
```

`docker compose stop shop-demo` makes the target **DOWN** ("Error scraping target") and `up` 0 within about 15
seconds; `docker compose up -d` brings it back at the next scrape.

## Add the node-exporter job (lesson 4)

`curl -s localhost:9100/metrics | grep '^node_load'` prints `node_load1`, `node_load15` and `node_load5`. Add this
job at the end of `prometheus/prometheus.yml`, indented like the `shop-demo` job, then check and reload:

```yaml
  - job_name: node-exporter
    static_configs:
      - targets: ["node-exporter:9100"]
```

```sh
docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml
curl -X POST localhost:9090/-/reload
```

You should see `SUCCESS: /etc/prometheus/prometheus.yml is valid prometheus config file syntax` and no output from
the reload. Within about 15 seconds Target health shows `node-exporter` with `1 / 1 up`, and `node_load1` returns
`node_load1{instance="node-exporter:9100", job="node-exporter"}`. `FAILED:` names the line to fix (usually an
indent); `failed to reload config:` means Prometheus kept its previous configuration.

## First PromQL queries (lesson 5)

On the **Query** page (http://localhost:9090/graph redirects there), press Enter or click **Execute**, then read the
**Table** tab (an instant query) or the **Graph** tab (a range query over the last hour by default).

| Query | You should see |
| --- | --- |
| `http_requests_total` | About seven series from `job="shop-demo"`, one per `method`, `route` and `status` |
| `http_requests_total{route="/checkout", status="500"}` | One series: the failed checkouts since `shop-demo` started |
| `sum by (status) (http_requests_total)` | One row per status, such as `{status="200"}` and `{status="500"}` |
| `http_requests_total{route="/checkout"}[1m]` | In the Table tab, two series with about four `value @ timestamp` samples each |

`curl -s localhost:8000/nope` prints `{"error": "not found"}`. Run it three times: after the next scrape,
`http_requests_total{route="other"}` returns a `status="404"` series with the value 3. **Empty query result** means a
spelling mistake or a DOWN target; the `status="500"` series can take a minute (about 3% of checkouts fail). In the
Graph tab, `http_requests_total[1m]` gives **Error executing query** with
`invalid expression type "range vector" for range query, must be Scalar or instant Vector`.

## rate() and histograms (lesson 6)

Give a freshly started lab five minutes, so `[5m]` windows hold enough samples. Values vary with your CPU:

| Query | You should see |
| --- | --- |
| `sum by (route) (rate(http_requests_total[5m]))` | One row per route in requests per second, `/products` highest (about 3) |
| `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))` | One row, `{}`, about 0.2 to 0.3: the estimated p95 in seconds |
| `rate(http_request_duration_seconds_sum[5m]) / rate(http_request_duration_seconds_count[5m])` | One average per method and route, `/checkout` about 0.2; `NaN` for a route with no requests in the window |

`rate()` on the gauge `http_requests_in_flight` shows a yellow **Query notice** (`metric might not be a counter`).
`histogram_quantile()` over a `sum()` without `by (le)` returns no data and a **Query warning** about `"le"`.

## Recording and alerting rules (lesson 7)

`docker compose exec prometheus promtool check rules /etc/prometheus/rules.yml` prints
`Checking /etc/prometheus/rules.yml` and ` SUCCESS: 3 rules found`. To load the file, add these lines between
`global` and `scrape_configs` in `prometheus/prometheus.yml`, then check and reload as in lesson 4 (promtool now
also prints ` SUCCESS: 1 rule files found`):

```yaml
rule_files:
  - rules.yml
```

Within 15 seconds http://localhost:9090/rules shows both groups with the health `ok`, `job:http_requests:rate5m`
returns `{job="shop-demo"}` near 5, and http://localhost:9090/alerts shows `ShopDemoDown` with no badge. After
`docker stop shop-demo` the rule shows `pending (1)` within about 30 seconds and `firing (1)` about a minute later;
`docker start shop-demo` resolves it. Until lesson 8 adds the `alerting` block, Prometheus sends the alert nowhere.

## Alertmanager routing, grouping and silences (lesson 8)

Check the Alertmanager config:

```sh
docker compose exec alertmanager amtool check-config /etc/alertmanager/alertmanager.yml
```

You should see `SUCCESS` on the `Checking` line, then `Found:` with ` - route`, ` - 1 inhibit rules` and
` - 3 receivers`. Then add this block to `prometheus/prometheus.yml`, between `global` and `scrape_configs`, and
check and reload Prometheus as in lesson 4:

```yaml
alerting:
  alertmanagers:
    - static_configs:
        - targets: ["alertmanager:9093"]
```

http://localhost:9090/alertmanager-discovery (**Status** > **Alertmanager discovery**) lists
`http://alertmanager:9093/api/v2/alerts` under **Active Alertmanagers**. Then:

1. `docker stop shop-demo`. About two minutes later (90 seconds until firing, then the 30 s `group_wait`),
   `docker compose logs webhook` shows a line like `=== … receiver=pager status=firing alerts=1 ===` and the JSON
   body. http://localhost:9093 lists `ShopDemoDown`.
2. Silence it. amtool prints the new silence's ID:

   ```sh
   docker compose exec alertmanager amtool silence add alertname=ShopDemoDown --alertmanager.url=http://localhost:9093 --comment="lab test" --duration=30m
   ```

   The alert leaves the default Alerts view; tick **Silenced** to see it with a **Silenced** button.
   `amtool alert query --silenced` (with the same `--alertmanager.url`) shows it with the State `suppressed`, and
   `amtool silence query` lists the silence.
3. Clean up: `amtool silence expire ID` (the printed ID, same `--alertmanager.url`), then `docker start shop-demo`.
   Within about two minutes the webhook prints a message with `status=resolved`.

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps both volumes
docker compose down -v   # the same, and also deletes prometheus-data and alertmanager-data (samples, silences)
```

## Troubleshooting

- **The port is already in use.** Port 8000, 9090, 9093 or 9100 is taken, usually by the `01-lab-setup` lab: run
  `docker compose down` there. Otherwise find the program with `lsof -i :9090` (macOS, Linux).
- **`shop-demo` or `loadgen` keeps restarting, with `can't open file` in its logs.** The `../01-lab-setup` folder is
  missing or was moved. Keep the cloned `course-labs/open-source-observability-stack` folder as it is.
- **`prometheus` or `alertmanager` keeps restarting.** `docker compose logs prometheus` (or `alertmanager`) names the
  config file and the line with the mistake.
- **A target is DOWN.** Read its error on Target health. `no such host`: the host name does not match a service on
  `obs-lab`. `connection refused`: wrong port. `localhost` inside the Prometheus container is Prometheus itself.
- **The reload answers `Lifecycle API is not enabled.`** Prometheus started without `--web.enable-lifecycle`: use
  this folder's `docker-compose.yml`.
- **Target health shows `UNKNOWN`.** Not scraped yet: wait 15 seconds and reload the page.
- **promtool or amtool prints `FAILED:`.** Fix the line it names: usually an indent or a misspelt key.
- **The Alerts page says `No rules found.`** `rule_files` is missing from `prometheus.yml`, or you did not reload.
- **`docker stop shop-demo` answers `No such container`.** Your container predates its fixed name: run
  `docker compose up -d` once.
- **Alertmanager discovery says `No active alertmanagers`.** The `alerting` block is missing or mis-indented, or
  Prometheus was not reloaded.
- **`docker compose logs webhook` shows only `Webhook receiver listening on port 5001`.** No notification yet: check
  that `ShopDemoDown` is `firing (1)` on the Prometheus Alerts page and wait the 30 s `group_wait`.
- **amtool answers `comment required by config`.** Add `--comment="…"` to `amtool silence add`.
