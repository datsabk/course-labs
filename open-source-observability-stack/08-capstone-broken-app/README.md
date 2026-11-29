# 08-capstone-broken-app: debug a broken shop-demo with the whole stack

The lab of lesson 21 (Capstone: Debug a Broken App with Open-Source Tools). Version 1.1.0 of `shop-demo` has just
been deployed, and customers say: "checkout feels slow and sometimes fails". Every tool of the course watches it,
so you can follow the evidence from the alert to the causes, fix them one at a time and prove the fix with
`./check-fix.sh`.

```
                 --metrics--> prometheus (port 9090) --alerts--> alertmanager (port 9093) --> webhook
shop-demo 1.1.0  --spans----> otel-collector --> jaeger (port 16686)
  (port 8000)    --logs-----> filebeat --> logstash --> elasticsearch (port 9200)
                 --profiles-> pyroscope (port 4040)
grafana (port 3000) reads Prometheus, Jaeger, Elasticsearch and Pyroscope
```

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo` | Release 1.1.0, built from `./shop-demo`: traces, metrics, JSON logs and CPU profiles | `127.0.0.1:8000` (the shop); metrics on 9464 inside the lab network only |
| `loadgen` | Pretend shoppers, about 5 requests per second, without `/report`. It waits for each answer, so slow checkouts lower the rate | none |
| `prometheus` | Prometheus `v3.16.0` with the alerting rules in `prometheus/rules.yml` | `127.0.0.1:9090` |
| `alertmanager`, `webhook` | Alertmanager `v0.35.1` with lesson 8's routes, and the receiver that prints each notification | `127.0.0.1:9093`; webhook 5001 inside only |
| `node-exporter` | Host CPU and memory for the dashboards' resource panels | 9100 inside only |
| `otel-collector`, `jaeger` | Collector contrib `0.166.0` (OTLP in, Jaeger out) and Jaeger `2.23.0`, traces in memory | `127.0.0.1:16686` (Jaeger UI) |
| `filebeat`, `logstash`, `elasticsearch` | Version `9.5.7`: lesson 17's pipeline into daily `shop-logs-*` indices; security off | `127.0.0.1:9200` |
| `pyroscope` | Grafana Pyroscope `2.4.4`, profiles kept inside the container | `127.0.0.1:4040` |
| `grafana` | Grafana OSS `13.3.2` with four data sources and lesson 10's **Shop Overview** dashboards | `127.0.0.1:3000` |

The lab reuses files from other folders, mounted read-only, so keep the whole `course-labs` folder together:
`../01-lab-setup/loadgen`, `../02-prometheus-alertmanager` (Alertmanager config, webhook), `../03-grafana`
(dashboards), `../05-elk` (Filebeat, Logstash) and `../06-correlate-signals` (Collector config).

The lesson: https://abhishekkothari.in/courses/open-source-observability-stack/debug-a-broken-app.html

## What changed in 1.1.0

The release notes, the first clue of any incident that starts after a deploy:

- **Coupons.** Every order gets the best valid coupon automatically (`best_coupon()` in `shop-demo/app.py`).
- **Payment timeout setting.** How long the shop waits for the payment provider now comes from
  `PAYMENT_TIMEOUT_MS` in `docker-compose.yml`, instead of a fixed 2 seconds.

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The 13 services, the `obs-lab` network and six volumes |
| `shop-demo/app.py` | The shop, release 1.1.0: routes, coupons, payment, JSON logs, three manual spans |
| `shop-demo/telemetry.py` | Traces (OTLP to the Collector), Prometheus metrics on port 9464, the Pyroscope SDK |
| `shop-demo/requirements.txt`, `shop-demo/Dockerfile` | `python:3.12.8-slim` plus the pinned packages of labs 04, 06 and 07; the image holds no code |
| `prometheus/prometheus.yml` | Scrape jobs `prometheus`, `shop-demo` (port 9464) and `node-exporter`, the rules file and Alertmanager |
| `prometheus/rules.yml` | `ShopDemoDown`, `CheckoutErrorsHigh` (over 5% of checkouts fail) and `CheckoutLatencyHigh` (checkout p95 over 0.4 s) |
| `grafana/provisioning/datasources/datasources.yml` | Data sources `Prometheus`, `Jaeger`, `Elasticsearch` (with lesson 19's `trace_id` link) and `Pyroscope` |
| `check-fix.sh` | Sends 40 checkouts and tests the two limits of the alerts: prints PASS or FAIL |

## Start

Stop the other labs first (`docker compose down` in their folders; in `04-otel-collector-jaeger`, use
`docker compose --profile app down`). Give Docker 6 to 8 GB of memory. Then:

```sh
cd 08-capstone-broken-app
docker compose up -d
```

The first start builds the shop's image and downloads the other images, which takes several minutes.

## Check that it works

```sh
docker compose ps
```

You should see 13 services with a STATUS of `Up`, and `shop-demo`, `prometheus`, `alertmanager` and
`elasticsearch` marked `(healthy)` within about a minute.

```sh
curl -s localhost:8000/
docker compose logs shop-demo | grep '"shop-demo started"'
```

The first command prints `{"service": "shop-demo", "version": "1.1.0", "routes": [...]}`. The second prints the
start-up log line with the version and the settings the shop runs with.

Two minutes after the start, open http://localhost:9093: you should see alerts firing. Open http://localhost:3000
(dummy login `admin` / `admin`; pick any new password, it is kept only in the `grafana-data` volume), then
**Dashboards** > **Shop Overview (improved)**: the error ratio and p95 latency stats are far from green.

## Where to look

| Question | Tool | Where |
| --- | --- | --- |
| Which alert fired? | Alertmanager | http://localhost:9093 (also http://localhost:9090/alerts) |
| Which signal broke, and since when? | Grafana | **Shop Overview (improved)**, Route `/checkout` |
| Which step of a checkout is slow? | Jaeger | http://localhost:16686: Service `shop-demo`, Span Name `POST /checkout`, Min Duration `500ms` |
| Why do checkouts fail? | Grafana Explore | Data source `Elasticsearch`, query type **Logs**, query `level:error` |
| Which code burns the CPU? | Pyroscope | http://localhost:4040: Service `shop-demo`, the CPU profile type `process_cpu` |

Stuck? Lesson 21 walks through the investigation and both fixes.

## Check your fix

After each fix, run:

```sh
./check-fix.sh
```

If it says `Permission denied`, run `chmod +x check-fix.sh` once, or start it with `bash check-fix.sh`. It needs
bash, curl, sort, sed and awk (on Windows, use WSL 2). With both faults still in place you should see something
like this (the numbers vary):

```
Sending 40 checkouts to http://localhost:8000 ...
errors:  13 of 40 checkouts failed (limit 2): FAIL
latency: p95 0.912 s (limit 0.4 s): FAIL
FAIL
```

When both are fixed, both lines say `ok` and the last line is `PASS`. The dashboards and alerts use 5-minute
windows, so they take about 5 more minutes to turn green and resolved.

## Start over

The lab's files come from git, so you can bring the faults back and practise again. `--force-recreate` makes a new
container, which reads both the restored setting and the restored code:

```sh
git checkout -- docker-compose.yml shop-demo/app.py
docker compose up -d --force-recreate shop-demo
```

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps the volumes
docker compose down -v   # the same, and also deletes the metrics, log indices, silences and Grafana's database
```

Jaeger and Pyroscope keep their data in memory or inside the container, so any `down` empties them.

## Troubleshooting

- **The port is already in use.** Port 3000, 4040, 8000, 9090, 9093, 9200 or 16686 is taken, usually by another
  lab: run `docker compose down` there. Otherwise find the program with `lsof -i :3000` (macOS, Linux).
- **`elasticsearch` shows `Exited (137)` or keeps restarting.** It ran out of memory. Stop the other labs, give
  Docker more memory (Docker Desktop: Settings > Resources) and run `docker compose up -d` again.
- **A container keeps restarting with `No such file or directory` or `ModuleNotFoundError`.** A folder this lab
  mounts from `../0N-...` is missing: keep the cloned `course-labs` folder as it is.
- **No alert after five minutes.** Open http://localhost:9090/targets: `shop-demo` should be UP. If it is DOWN,
  read `docker compose logs shop-demo`.
- **Jaeger lists no `shop-demo` service, or Pyroscope no `shop-demo`.** Wait 20 seconds and reload: spans leave in
  5-second batches and profiles every 10 seconds.
- **The Elasticsearch search shows nothing.** Widen Explore's time picker, and check that
  `curl -s 'localhost:9200/_cat/indices/shop-logs-*?v'` lists an index. If not, read
  `docker compose logs logstash` and `docker compose logs filebeat`, as in `../05-elk/README.md`.
- **Everything is very slow and loadgen reports requests "without a response".** Your laptop's CPU is busy: close
  other programs. The coupon fault costs CPU on every checkout, so a slower CPU makes it worse.
