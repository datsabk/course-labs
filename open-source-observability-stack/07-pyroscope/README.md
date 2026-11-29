# 07-pyroscope: continuous profiling of shop-demo with Grafana Pyroscope

The lab of lesson 20 (Continuous Profiling with Grafana Pyroscope, Hands-On). The shop runs with the Pyroscope
SDK, which pushes a CPU profile to the Pyroscope server every 10 seconds. You read the flame graphs in Pyroscope's
own UI, and compare a slow minute with a normal one in Grafana's Profiles Drilldown app:

```
shop-demo + Pyroscope SDK --push, every 10 s--> pyroscope (port 4040: UI and API) <--reads-- grafana (port 3000)
```

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo` | 01-lab-setup's shop, unchanged, started by `shop-demo/profiled.py` with the Pyroscope SDK (`pyroscope-io` 1.4.0) as application `shop-demo` | `127.0.0.1:8001` |
| `loadgen` | Pretend shoppers, about 5 requests per second, with `SKIP_PATHS=/report`: every CPU-heavy report in the profiles is one you sent | none |
| `pyroscope` | Grafana Pyroscope `2.4.4`, one process, profiles kept inside the container | `127.0.0.1:4040` (UI and API) |
| `grafana` | Grafana OSS `13.3.2` with a provisioned Pyroscope data source and the Profiles Drilldown app (`grafana-pyroscope-app` 3.2.0) | `127.0.0.1:3000` |

The lab mounts `../01-lab-setup/shop-demo` and `../01-lab-setup/loadgen` read-only, so keep the whole
`course-labs` folder together.

The lesson: https://abhishekkothari.in/courses/open-source-observability-stack/continuous-profiling-with-pyroscope.html

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The four services, the `obs-lab` network and the `grafana-data` volume |
| `shop-demo/profiled.py` | Calls `pyroscope.configure()` (application name, server address, sample rate, a `version` tag), then starts 01-lab-setup's shop |
| `shop-demo/requirements.txt`, `shop-demo/Dockerfile` | `python:3.12.8-slim` plus `pyroscope-io==1.4.0`; the image holds no code |
| `grafana/provisioning/datasources/pyroscope.yml` | The `Pyroscope` data source, `http://pyroscope:4040` |

## Start

Stop the other labs first (`docker compose down` in their folders; in `04-otel-collector-jaeger`, use
`docker compose --profile app down`). Then:

```sh
cd 07-pyroscope
docker compose up -d
```

The first start builds the shop's image (pip downloads `pyroscope-io`), downloads the Pyroscope and Grafana
images, and Grafana downloads the Profiles Drilldown plugin from grafana.com, so it takes a few minutes. Later
starts take seconds.

## Check that it works

```sh
docker compose ps
```

You should see four services with a STATUS of `Up`, and `shop-demo` marked `(healthy)` within about 20 seconds.

```sh
curl -s localhost:4040/ready
curl -s localhost:8001/report
```

The first command prints `ready`. During the first seconds it may print a "not ready" message instead (HTTP 503):
wait and run it again. The second prints the report: `{"report": "sales", "days": 30, "total": 86399041}`. It is
CPU-heavy, so it takes about a tenth of a second or more, depending on your CPU.

## Find the hot function (lesson 20's try-it)

1. Send five reports:

   ```sh
   for i in $(seq 5); do curl -s localhost:8001/report > /dev/null; done
   ```

2. Wait 10 to 20 seconds, so that the SDK's next upload has arrived. Open http://localhost:4040.
3. Choose the **Service** `shop-demo` and the CPU **Profile Type** (its name starts with `process_cpu`). The
   service `pyroscope` is the server profiling itself.
4. You should see a timeline of CPU time that stays near zero, with a bump where your reports ran, and a flame graph
   below it. Pyroscope draws the root, `total`, at the top and each function's callees below it. The widest box at
   the bottom of the deep column is `compute_report`, the loop in `../01-lab-setup/shop-demo/app.py`, with its
   caller `build_report` just above it.
5. Drag across the bump on the timeline. The flame graph redraws for that window only, and `compute_report`
   fills almost its whole width.

## Compare a slow minute with a normal one (Profiles Drilldown)

1. Make a slow minute: send 100 reports in a row (10 to 30 seconds, depending on your CPU), then wait two minutes.

   ```sh
   for i in $(seq 100); do curl -s localhost:8001/report > /dev/null; done
   ```

2. Open http://localhost:3000 and sign in with the dummy login `admin` / `admin` (pick any new password; it is kept
   only in the `grafana-data` volume). Open http://localhost:3000/a/grafana-pyroscope-app/explore, or
   **Drilldown** > **Profiles** in the menu. **All services** lists `shop-demo` and `pyroscope`.
3. Open the **Flame graph** tab for `shop-demo` with the CPU profile type: the same flame graph as on port 4040.
4. Open the **Diff flame graph** tab. Drag across a quiet minute on the **Baseline** chart and across the bump on
   the **Comparison** chart. The diff compares each function's share of the total: you should see `build_report`
   and `compute_report` in red (their share grew), and frames that parse requests and write replies and logs in
   green (their share shrank).

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps the grafana-data volume
docker compose down -v   # the same, and also deletes Grafana's database and its downloaded plugin
```

Pyroscope keeps profiles inside its container, so any `down` empties it.

## Troubleshooting

- **The port is already in use.** Port 3000, 4040 or 8001 is taken, usually by another lab: run
  `docker compose down` there. Otherwise find the program with `lsof -i :4040` (macOS, Linux).
- **`shop-demo` keeps restarting with `ModuleNotFoundError: No module named 'app'`.** The
  `../01-lab-setup/shop-demo` folder is missing or was moved: keep the cloned folder as it is. With
  `No module named 'pyroscope'`, rebuild the image: `docker compose up -d --build shop-demo`.
- **`shop-demo` is missing from the Service list.** Wait 20 seconds and reload: the first upload comes 10 seconds
  after the start. Check that the shop reaches the server:
  `docker compose exec shop-demo python -c "import urllib.request; print(urllib.request.urlopen('http://pyroscope:4040/ready').read())"`
  should print `b'ready'`.
- **The flame graph is almost empty.** The shop uses little CPU between reports, because `loadgen` skips
  `/report` and most other requests sleep. Send reports, wait 10 seconds, and make sure the time range covers them.
- **Grafana has no Profiles Drilldown.** The plugin is downloaded on the first start, which needs internet access.
  Read `docker compose logs grafana | grep -i pyroscope-app`, then run `docker compose restart grafana`.
