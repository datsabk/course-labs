# 03-grafana: Grafana with a provisioned Prometheus data source

The lab of the course's Grafana section (lessons 9 to 11). It starts six services:

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo` | The demo shop from `01-lab-setup`, with its `/metrics` page | `127.0.0.1:8000` |
| `loadgen` | Pretend shoppers, about 5 requests per second | none (it only talks to `shop-demo` inside the lab network) |
| `node-exporter` | node_exporter `v1.13.1`: host metrics as a `/metrics` page | `127.0.0.1:9100` |
| `prometheus` | Prometheus `v3.16.0`, scraping `prometheus`, `shop-demo` and `node-exporter` every 15 seconds | `127.0.0.1:9090` |
| `grafana` | Grafana OSS `13.3.2`: dashboards, Explore and alerting, with Prometheus provisioned as its data source | `127.0.0.1:3000` |
| `webhook` | The small Python receiver from `02-prometheus-alertmanager`: prints every notification Grafana alerting sends (lesson 11) | none (port 5001 inside the lab network) |

`shop-demo` and `loadgen` run the code in `../01-lab-setup`, and `webhook` the code in
`../02-prometheus-alertmanager/webhook`, mounted read-only, so keep the whole `course-labs` folder together. Stop the
other labs first (`docker compose down` in their folders): they publish the same ports.

Grafana stores no metrics. Each panel sends its PromQL query to Prometheus when it is drawn. Grafana's own
database (SQLite, in the `grafana-data` volume) keeps users, saved dashboards and settings.

The lessons are listed at https://abhishekkothari.in/courses/open-source-observability-stack/index.html

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The six services, the `obs-lab` network and the `prometheus-data` and `grafana-data` volumes |
| `prometheus/prometheus.yml` | Scrape every 15 seconds: Prometheus itself, `shop-demo` and `node-exporter` |
| `grafana/provisioning/datasources/prometheus.yml` | Adds the data source `Prometheus` (uid `prometheus`, URL `http://prometheus:9090`) as the default, read-only in the UI |
| `grafana/provisioning/dashboards/dashboards.yml` | A dashboard provider: loads every JSON file in `/etc/grafana/dashboards`, checks for changes every 10 seconds |
| `grafana/provisioning/alerting/contact-points.yml` | Adds the contact point `webhook`, which POSTs each notification's JSON to `http://webhook:5001/` (lesson 11) |
| `dashboards/shop-overview.json` | The provisioned **Shop Overview** dashboard: request rate by route, error ratio and p95 latency, with a `route` drop-down |
| `dashboards/shop-overview-improved.json` | **Shop Overview (improved)**, lesson 10's redesign: a row of health stats, then rate, errors and latency with threshold lines, then host memory and CPU, plus a `Deploys` annotation that marks each `shop-demo` restart |
| `generate-errors.sh` | Recreates `shop-demo` so that half of all checkouts fail (`./generate-errors.sh`), or back to 3% (`./generate-errors.sh stop`) (lesson 11) |

`grafana/provisioning` is mounted read-only at `/etc/grafana/provisioning` (the image's provisioning folder), and
`dashboards` at `/etc/grafana/dashboards`. Grafana reads the provisioning files when it starts.

## Start

```sh
cd 03-grafana
docker compose up -d
```

The first start downloads the images, which takes a minute or so. Grafana waits until Prometheus is healthy.

## Check that it works

```sh
docker compose ps
```

You should see six services with a STATUS of `Up`; `shop-demo` and `prometheus` show `(healthy)` within about
20 seconds. The PORTS column shows `127.0.0.1:3000->3000/tcp` for `grafana`; `webhook` publishes no port.

`curl localhost:3000/api/health` answers a small JSON object with `"database": "ok"` and `"version": "13.3.2"`
once Grafana is ready (`Connection refused` or an empty reply for a few seconds while it starts).

Then, in a browser:

1. Open http://localhost:3000 and sign in with the dummy login `admin` / `admin`. Grafana asks you to choose a
   new password; pick any, it is stored only in the `grafana-data` volume.
2. **Connections** > **Data sources** (http://localhost:3000/connections/datasources): you should see `Prometheus`
   marked as the default. Open it: the settings are read-only because they come from the provisioning file.
   The test button at the bottom answers `Successfully queried the Prometheus API.`
3. **Dashboards**: you should see **Shop Overview** and **Shop Overview (improved)**. Open Shop Overview: three
   panels draw lines within a minute or two.

## Your first panel (lesson 9)

**Dashboards** > **New** > **New dashboard** > **+ Add visualization** > **Configure visualization**. Prometheus is
preselected. In the query editor, switch from **Builder** to **Code**, type:

```
sum(rate(http_requests_total[5m]))
```

and click **Refresh**. You should see one line near 5 (requests per second) in a **Time series** visualization.
Give the panel a title, click **Save**, give the dashboard a title, click **Save** again, then **Back** and
**Exit edit**. **No data** usually means the time range is in the past or Prometheus has not scraped yet: set
the time picker to **Last 15 minutes** and wait a minute.

**Explore** (left menu, http://localhost:3000/explore) runs one-off queries without saving a dashboard.

## Provisioned dashboards

`dashboards/shop-overview.json` is loaded by the provider in `grafana/provisioning/dashboards/dashboards.yml`.
Change a panel in the UI and click **Save**: Grafana shows **Cannot save provisioned dashboard**, because the file
is the source of truth (`allowUiUpdates: false`). Edit the JSON file instead; Grafana picks up the change within
10 seconds, and a browser reload shows it. To get a dashboard's JSON from the UI, use the **Export** icon >
**Export as code**.

With `updateIntervalSeconds` at 10 or less, Grafana waits for file-change events, and with some Docker bind mounts
those events never arrive. If an edited file does not show up within a minute, run `docker compose restart grafana`:
Grafana reads every provisioning file when it starts.

## Dashboard design (lesson 10)

- **The `route` drop-down.** On **Shop Overview**, pick `/checkout` in the **Route** drop-down at the top: the
  panels redraw for that route only, and the error ratio rises to about 3% (the `CHECKOUT_ERROR_RATE` of
  `shop-demo`). Pick **All** to go back. To see where the values come from, click **Edit**, then the
  **Dashboard options** icon in the toolbar, click `route` under **Variables** in the sidebar, and click
  **Open variable editor**: the values are the `route` label of `http_requests_total`, saved in the JSON file as
  `label_values(http_requests_total, route)`. Click **Exit edit** and discard.
- **The redesign.** Open **Shop Overview (improved)**: health stats on top (Shop up, requests per second, error
  ratio, p95 latency), then the three graphs with threshold lines, then memory and CPU of the Docker host from
  `node-exporter`. The resource panels ignore the `route` drop-down, because those metrics have no `route` label.
- **Deploy markers.** The `Deploys` annotation draws an orange marker where `process_start_time_seconds` of
  `shop-demo` changed, which happens on every restart. Simulate a deploy:

  ```sh
  docker compose restart shop-demo
  ```

  You should see orange markers on the time series panels just after the restart, within about two minutes (one
  scrape, the annotation's one-minute step, then the dashboard's 30-second refresh).
- **Saving a change as JSON.** Grafana refuses to save a provisioned dashboard from the UI. In the
  **Cannot save provisioned dashboard** dialog, open **Advanced options**, choose the **Classic** model, click
  **Copy JSON to Clipboard**, paste it over the dashboard's file in `dashboards/`, and run
  `docker compose restart grafana`. `git restore dashboards/shop-overview.json` puts the lab's version back.

## Grafana alerting (lesson 11)

Lab copy older than lesson 11? Run `git pull`, `docker compose up -d` (creates `webhook`), then
`docker compose restart grafana` (it reads `grafana/provisioning/alerting` only at start).

1. **Contact point.** http://localhost:3000/alerting/notifications lists `webhook`, read-only because it comes
   from `grafana/provisioning/alerting/contact-points.yml`.
2. **Alert rule.** http://localhost:3000/alerting/list > **+ New alert rule**. Name `ShopHighErrorRatio`. Query
   in **Code** mode (below), condition **Is above** `0.05` (leave any reducer on **Last**); **Preview** shows about
   `0.007`. **+ New folder** `shop-demo`, label `severity` = `page`. **New evaluation group** `shop-demo-alerts`,
   interval `30s`, **Pending period** `1m`. Contact point `webhook`, summary `shop-demo error ratio is above 5%`.
   **Save**: the rule shows **Normal**.

   ```
   sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m]))
   ```

3. **Make it fire** with `./generate-errors.sh` (`Permission denied`: run `chmod +x generate-errors.sh` once). It
   prints `shop-demo now fails a share of 0.5 of checkouts with HTTP 500.` You should see **Pending** about 2
   minutes later (the `[5m]` window needs that long to pass 5%) and **Firing** a minute after that.
4. **Read it.** About 30 seconds later, `docker compose logs webhook` shows
   `=== … receiver=webhook status=firing alerts=1 ===` and the JSON, with labels `alertname`, `grafana_folder`
   and `severity`.
5. **Clean up.** `./generate-errors.sh stop` (or a plain `docker compose up -d`) sets the rate back to 0.03. About
   3 minutes later the rule is **Normal**; within 5 more minutes the webhook prints `status=resolved`.

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps both volumes
docker compose down -v   # the same, and also deletes prometheus-data and grafana-data
```

`down -v` deletes the dashboards and alert rules you saved in the UI and your new admin password (the login is
`admin` / `admin` again). Provisioned dashboards and the `webhook` contact point come back on the next start,
because they live in files.

## Troubleshooting

- **The port is already in use.** Port 3000, 8000, 9090 or 9100 is taken, usually by another lab: run
  `docker compose down` there. Otherwise find the program with `lsof -i :3000` (macOS, Linux).
- **`shop-demo` or `loadgen` keeps restarting, with `can't open file` in its logs.** The `../01-lab-setup` folder is
  missing or was moved. Keep the cloned `course-labs/open-source-observability-stack` folder as it is.
- **`grafana` keeps restarting.** `docker compose logs grafana` names the provisioning file and the problem,
  usually a YAML indent or a misspelt key.
- **Prometheus is missing under Data sources.** The provisioning folder was not mounted: run `docker compose up -d`
  from this folder, so the relative paths in `docker-compose.yml` resolve.
- **A panel says `No data`.** Check the time range in the top right and that `loadgen` runs (`docker compose ps`).
  In Prometheus, http://localhost:9090/targets should show `shop-demo` as **UP**.
- **The login `admin` / `admin` fails.** You changed the password in an earlier session. Use that one, or reset the
  lab with `docker compose down -v`.
- **No `webhook` under Contact points.** Run `docker compose restart grafana`; `docker compose logs grafana` names
  the file if its YAML is wrong.
- **Still Normal 3 minutes after `./generate-errors.sh`.** `docker compose exec shop-demo env` should list
  `CHECKOUT_ERROR_RATE=0.5`, and Shop Overview's error ratio should be past 5%.
- **No Data or Error.** No Data: the query returned nothing (is `shop-demo` stopped?). Error: the query failed (is
  `prometheus` stopped?). Each also sends a `DatasourceNoData` or `DatasourceError` alert to `webhook`.
