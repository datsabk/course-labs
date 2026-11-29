# 05-elk: Elasticsearch, Logstash, Kibana and Filebeat

The lab of the course's ELK section (lessons 16 to 18). It ships `shop-demo`'s JSON log lines through Filebeat and
Logstash into a single-node Elasticsearch, where Kibana searches and charts them:

```
shop-demo log file -> Filebeat -> Logstash (port 5044) -> Elasticsearch (port 9200) -> Kibana (port 5601)
```

| Service | What it is | Port |
| --- | --- | --- |
| `shop-demo` | The shop from `01-lab-setup`. It appends one JSON line per request to `/var/log/shop-demo/shop-demo.log` in the `shop-logs` volume | `127.0.0.1:8000` |
| `loadgen` | Pretend shoppers, about 5 requests per second, so about 5 log lines per second | none |
| `filebeat` | Filebeat `9.5.7`: tails the log file (the volume is mounted read-only) and sends each new line to Logstash | none |
| `logstash` | Logstash `9.5.7`: parses each JSON line into fields and writes it to a daily `shop-logs-YYYY.MM.dd` index | port 5044 inside the lab network only |
| `elasticsearch` | Elasticsearch `9.5.7`, one node (`es01`, cluster `obs-lab`): stores and indexes the log documents | `127.0.0.1:9200` (REST API) |
| `kibana` | Kibana `9.5.7`: the web UI to search and chart the logs | `127.0.0.1:5601` |

Lessons that use this folder:

16. [What Is the ELK Stack? Elasticsearch, Logstash, Kibana](https://abhishekkothari.in/courses/open-source-observability-stack/what-is-the-elk-stack.html)
17. [Ship Logs with Filebeat and Logstash, Hands-On](https://abhishekkothari.in/courses/open-source-observability-stack/ship-logs-with-filebeat-and-logstash.html)
18. [Search and Visualise Logs in Kibana, Hands-On](https://abhishekkothari.in/courses/open-source-observability-stack/search-logs-in-kibana.html)

## Files

| File | What it does |
| --- | --- |
| `docker-compose.yml` | The six services, the `obs-lab` network and three volumes: `shop-logs` (the log file), `es-data` (the indices) and `filebeat-data` (Filebeat's registry) |
| `filebeat/filebeat.yml` | One `filestream` input for `/var/log/shop-demo/*.log` and an `output.logstash` to `logstash:5044` |
| `logstash/pipeline/shop-logs.conf` | The pipeline: `beats` input on port 5044; `json`, `drop` (successful `GET /` lines), `date` and `mutate` filters; `elasticsearch` output to the index `shop-logs-%{+YYYY.MM.dd}` |

`shop-demo` and `loadgen` run the code in `../01-lab-setup`, mounted read-only, so keep that folder next to this one.

## Lab-only shortcuts

These settings keep the lab small. Never run a real system like this:

- **Security is off** (`xpack.security.enabled: "false"`): no passwords and no TLS, so anyone who can reach port
  9200 can read or delete every index. The ports listen on 127.0.0.1 only, and the data is fake.
- **One node** (`discovery.type: single-node`): there is nowhere to put replica copies, so the cluster health is
  `yellow` as soon as the first `shop-logs-*` index exists. That is normal here.
- **Fixed heaps**: 1 GB for Elasticsearch (`ES_JAVA_OPTS`) and 512 MB for Logstash (`LS_JAVA_OPTS`).
- **No disk watermarks** (`cluster.routing.allocation.disk.threshold_enabled: "false"`): normally Elasticsearch
  stops placing new shards on a disk that is over 90% full.

## Start

Stop the previous lab first (`docker compose down` in its folder; in `04-otel-collector-jaeger`, use
`docker compose --profile app down`). Give Docker 6 to 8 GB of memory. Then:

```sh
cd 05-elk
docker compose up -d
```

The first start downloads four Elastic images, which takes a few minutes. Compose then waits until Elasticsearch
passes its health check before it starts Logstash and Kibana, so the command itself can take a minute or more.

## Check that it works

```sh
docker compose ps
```

You should see six services with a STATUS of `Up`, and `elasticsearch` and `shop-demo` marked `(healthy)`. The
PORTS column shows `127.0.0.1:9200->9200/tcp`, `127.0.0.1:5601->5601/tcp` and `127.0.0.1:8000->8000/tcp`.

```sh
curl -s localhost:9200
```

You should see the cluster's details as JSON, trimmed here:

```
{
  "name" : "es01",
  "cluster_name" : "obs-lab",
  ...
  "version" : {
    "number" : "9.5.7",
    ...
  },
  "tagline" : "You Know, for Search"
}
```

```sh
curl -s 'localhost:9200/_cluster/health?pretty'
```

You should see `"status" : "green"` or `"status" : "yellow"`, with `"number_of_nodes" : 1`. Yellow is normal here:
once Logstash has created a `shop-logs-*` index, that index's replica cannot be placed on the only node.
`"unassigned_primary_shards" : 0` tells you no data is missing.

```sh
curl -s 'localhost:9200/_cat/indices/shop-logs-*?v&h=health,index,docs.count'
```

About a minute after the start, you should see a header line and then one line per day: `yellow`, the index name
with the day in UTC (for example `shop-logs-2026.11.27`) and a document count that grows each time you run the
command, by about 4 per second (the pipeline drops the successful `GET /` lines, about one request in ten).

To see each hop of the log pipeline on its own:

```sh
docker compose logs filebeat | grep "Connection to"
docker compose logs logstash | grep -E "Starting input listener|Pipelines running"
```

You should see `Connection to backoff(async(tcp://logstash:5044)) established` from Filebeat, and from Logstash a
`Starting input listener` line with the address `0.0.0.0:5044`, then `Pipelines running` with a count of 1.

Then open http://localhost:5601: you should see Kibana's home page. While Kibana is still starting, the page says
`Kibana server is not ready yet`: wait a minute and reload.

## Search the logs in Kibana

Lesson 18 walks through these steps:

1. In Kibana, find the **Data Views** page (type `Data Views` in the search field at the top, or open Stack
   Management in the main menu) and select **Create data view**.
2. Name: `shop-logs`. Index pattern: `shop-logs-*`. Timestamp field: `@timestamp`. Select
   **Save data view to Kibana**.
3. Open **Discover**, pick `shop-logs` in the data view menu and search `level: "error" and route: "/checkout"`.

You should see only failed checkouts (`message` `checkout failed`, `error` `payment provider timed out`, `status`
500), roughly two a minute, and a histogram of when they happened. No results: widen the time picker (top right)
to Last 1 hour. Kibana keeps data views, saved searches and dashboards in its own indices in Elasticsearch, so
`docker compose down` keeps them and `docker compose down -v` deletes them.

## Stop and clean up

```sh
docker compose down      # stop and remove the containers and the network; keeps the indices and the log file
docker compose down -v   # the same, and also deletes the volumes: the indices, the log file and Filebeat's registry
```

## Troubleshooting

- **The port is already in use.** Port 8000, 9200 or 5601 is taken, usually by another lab: run
  `docker compose down` there. Otherwise find the program with `lsof -i :9200` (macOS, Linux).
- **`elasticsearch` shows `Exited (137)` or keeps restarting.** Exit code 137 means it was killed, usually for lack
  of memory. Stop the other labs, give Docker more memory (Docker Desktop: Settings > Resources), and check with
  `docker stats --no-stream`. Then run `docker compose up -d` again.
- **`up` ends with a message that `elasticsearch` is unhealthy.** Read `docker compose logs elasticsearch`: the last
  lines name the problem. Run `docker compose up -d` again once it is fixed.
- **The logs warn about `vm.max_map_count` (Linux).** The single-node lab only warns. To follow Elastic's advice,
  run `sudo sysctl -w vm.max_map_count=1048576` on the Linux host (Docker Desktop users can ignore it).
- **`curl localhost:9200` prints nothing.** Elasticsearch is still starting: wait until `docker compose ps` shows
  `(healthy)`. Use `localhost`, not your machine's network address: the port listens on 127.0.0.1 only.
- **No `shop-logs-*` index after two minutes.** Check each hop in order: `docker compose logs shop-demo` (lines are
  written), `docker compose logs filebeat` (connection errors to `logstash:5044`), `docker compose logs logstash`
  (pipeline errors). A few `Failed to connect to backoff(async(tcp://logstash:5044))` lines with
  `connection refused` are normal in the first minute, while Logstash starts; Filebeat keeps retrying.
- **Filebeat ships nothing, with no error.** A path in `filebeat/filebeat.yml` that matches no file is not an error:
  Filebeat keeps looking for one (every 10 seconds by default). Check what the container sees with
  `docker compose exec filebeat ls -l /var/log/shop-demo/`: you should see `shop-demo.log`.
- **Documents tagged `_jsonparsefailure`.** The line was not valid JSON: Logstash stores it anyway, with the raw text
  in `message`. Count them with `curl -s 'localhost:9200/shop-logs-*/_count?q=tags:_jsonparsefailure'`. To make
  one on purpose: `docker compose exec shop-demo sh -c 'echo "this line is not JSON" >> /var/log/shop-demo/shop-demo.log'`.
- **Times look hours off.** shop-demo writes UTC with a `Z`, so Logstash reads the zone from the text, and the index
  name uses the UTC day. A log time written without a zone is read in Logstash's own time zone: set `timezone` in the
  `date` filter for such logs.
- **You changed `shop-logs.conf`.** Run `docker compose restart logstash`, then check `docker compose logs logstash`
  for a `Pipelines running` line. A syntax error is printed there instead, with the line and column.
