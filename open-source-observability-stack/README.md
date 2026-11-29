# Open-Source Observability Stack: labs

These are the hands-on labs for the free course
[Open-Source Observability Stack](https://abhishekkothari.in/courses/open-source-observability-stack/index.html).
You build a small observability lab on your own laptop with Docker Compose: a demo shop app called `shop-demo`
and a load generator, then Prometheus and Alertmanager, Grafana, the OpenTelemetry Collector with Jaeger,
the ELK stack (Elasticsearch, Logstash, Kibana, plus Filebeat) and Grafana Pyroscope. In the last lab you use
all of them together to find and fix the faults in a broken version of the app. Each folder belongs to one
section of the course, and the lessons tell you which folder to open and what to try.

Everything runs locally from public open-source images. You do not need a cloud account or any paid service.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | Runs every container in the labs | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 (the `docker compose` plugin) | Starts each lab from its `docker-compose.yml` | `docker compose version` (expect v2.x) |
| curl | To call the app and the tools' HTTP APIs | `curl --version` |
| A bash shell | For the helper scripts such as `./generate-traffic.sh` and `./check-fix.sh` (on Windows, use WSL 2) | `bash --version` |
| A web browser | For the Prometheus, Alertmanager, Grafana, Jaeger, Kibana and Pyroscope UIs | open http://localhost:3000 once a lab is up |

Machine resources:

- **Memory:** give Docker at least 4 GB for the early labs and 6 to 8 GB for the labs that run Elasticsearch
  (`05-elk`, `06-correlate-signals` and `08-capstone-broken-app`). Check what Docker can use with `docker info --format '{{.MemTotal}}'`
  (the value is in bytes). On Docker Desktop you change it under Settings > Resources.
- **Disk:** about 10 GB free for the images. The first `docker compose up` in each lab downloads them, so it takes
  a few minutes; later starts are quick.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/open-source-observability-stack
ls
```

You should see the numbered lab folders listed below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/open-source-observability-stack

## The lab folders

Folders are shared: several lessons use the same folder, and each lab builds on what the earlier ones taught.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-lab-setup/` | The base Compose setup: `shop-demo` on port 8000 and `loadgen` on a shared `obs-lab` network, plus the everyday `docker compose` commands | 1. The Open-Source Observability Stack: A Beginner's Map; 2. Set Up an Observability Lab with Docker Compose |
| `02-prometheus-alertmanager/` | Prometheus scraping `shop-demo` and a node exporter, your first PromQL queries, recording and alerting rules checked with `promtool`, and Alertmanager routing alerts to a webhook receiver, with silences from the UI and `amtool` | 3. What Is Prometheus?; 4. Prometheus Scrape Configs and Exporters; 5. PromQL Basics; 6. PromQL rate() and Histograms; 7. Prometheus Recording and Alerting Rules; 8. Alertmanager Routing, Grouping and Silences |
| `03-grafana/` | Grafana with Prometheus provisioned as a data source, the provisioned Shop Overview dashboard with a `route` variable and its redesigned version with health stats, thresholds and deploy markers, and a Grafana alert rule sending to a webhook contact point | 9. What Is Grafana?; 10. Grafana Dashboard Design; 11. Grafana Alerting |
| `04-otel-collector-jaeger/` | An OpenTelemetry Collector pipeline (OTLP in, debug and Jaeger out), the instrumented `shop-demo-otel` app with a manual span, and trace search in Jaeger | 12. What Is the OpenTelemetry Collector?; 13. OTel Collector Pipelines; 14. Instrument an App with OpenTelemetry; 15. View and Search Traces in Jaeger |
| `05-elk/` | A single-node Elasticsearch, Filebeat shipping `shop-demo` JSON logs through a Logstash pipeline into daily `shop-logs-*` indices, and Kibana to search and chart them | 16. What Is the ELK Stack?; 17. Ship Logs with Filebeat and Logstash; 18. Search and Visualise Logs in Kibana |
| `06-correlate-signals/` | The traced `shop-demo-otel` with metrics, traces and logs, and Grafana with Prometheus, Jaeger and Elasticsearch data sources linked by `trace_id`: exemplars on the latency histogram and a link from log lines to traces | 19. Correlate Metrics, Logs and Traces in One Workflow |
| `07-pyroscope/` | A Pyroscope server and the Pyroscope SDK in `shop-demo`, with CPU flame graphs of the slow `/report` endpoint, and Grafana's Profiles Drilldown app to compare a slow minute with a normal one in a diff flame graph | 20. Continuous Profiling with Grafana Pyroscope |
| `08-capstone-broken-app/` | The whole stack around a new, broken version of `shop-demo`: follow the alert, dashboards, traces, logs and profiles to the faults, fix them and prove it with `./check-fix.sh` | 21. Capstone: Debug a Broken App with Open-Source Tools |

The lessons are at https://abhishekkothari.in/courses/open-source-observability-stack/index.html.

## How the labs work

Every lab folder has its own `README.md`. It tells you how to start the lab, which ports it uses, what you should
see when it works, and how to stop it and clean up. The usual loop for a Docker Compose lab is:

```sh
cd 02-prometheus-alertmanager     # the folder the lesson names
docker compose up -d              # start the lab in the background
docker compose ps                 # every service should be running (or healthy)
docker compose logs -f <service>  # follow one service's logs; Ctrl+C to stop following
docker compose down -v            # stop the lab and delete its containers, network and volumes
```

Some things to know:

- **One lab at a time.** The labs reuse the same ports (Prometheus on 9090, Grafana on 3000 and so on), so run
  `docker compose down -v` in one lab folder before you start the next. If `up` fails with "port is already
  allocated", another lab or program is still using that port. In `04-otel-collector-jaeger`, once you have
  started `shop-demo-otel`, use `docker compose --profile app down -v`: the app sits in a Compose profile, and a
  plain `down` leaves it running.
- **Localhost only.** Every published port listens on 127.0.0.1 only, so the tools are reachable from your own
  machine and not from your network. Open them as `http://localhost:<port>`.
- **Dummy passwords only.** Any login in the labs uses a dummy password, for example Grafana's `admin` / `admin`,
  and Elasticsearch runs with security turned off. That keeps the labs simple; never run a real system like this.
- **`down -v` resets a lab.** The `-v` flag also deletes the lab's volumes (stored metrics, dashboards you saved in
  the UI, log indices). Leave it out if you want to keep that data for the next session.

The main ports you will meet across the labs:

| Port | Tool |
| --- | --- |
| 8000, 8001 | `shop-demo`, and the instrumented `shop-demo-otel` |
| 9090 | Prometheus |
| 9093 | Alertmanager |
| 3000 | Grafana |
| 4317, 4318, 13133 | OpenTelemetry Collector: OTLP gRPC, OTLP HTTP, health check |
| 16686 | Jaeger UI |
| 9200 | Elasticsearch |
| 5601 | Kibana |
| 4040 | Pyroscope |

Each lab's own README lists exactly the ports that lab publishes.

## Troubleshooting

- **A container keeps restarting:** run `docker compose logs <service>`. Config errors usually name the file and
  the line or the misspelt component.
- **Elasticsearch exits or Kibana never becomes ready:** Docker is short of memory. Raise Docker's memory limit and
  stop other labs, then run `docker compose up -d` again.
- **Nothing shows up in a UI:** check the time range in the top right, and that `loadgen` is running with
  `docker compose ps`.
