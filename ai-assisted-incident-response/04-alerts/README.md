# 04-alerts: alert rules that fire for real, and AI summaries of them

Lessons: [Prometheus Alerts on kind: Rules That Fire for Real](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/prometheus-alerts-on-kind.html)
and [AI Summaries for Prometheus Alerts via a Webhook](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/ai-summaries-for-prometheus-alerts.html)

This folder adds three Prometheus alert rules for the shop app and two Alertmanager routes, then gives you faults that
make each rule fire. Its second half, the summariser, turns each firing alert into a three-line AI summary:

| File | What it is |
| --- | --- |
| `alert-rules.yaml` | Extra Helm values for the lab's `prometheus` release: the rule group `shop` (three rules) and two Alertmanager routes |
| `load-rules.sh` | Adds `alert-rules.yaml` to the release with `helm upgrade`, waits for the reload, checks the rules with `promtool` |
| `break.sh` | The faults: `errors` and `slow` are new here; `oom`, `env` and `image` run `../02-break-app/break.sh` |
| `show-alerts.sh` | Prints each rule's state and every alert in Alertmanager, with receiver, labels and annotations. Changes nothing |
| `alerts.py` | Parses both APIs' answers for the scripts above and `connect.sh` |
| `summariser.py`, `enrich.py` | The webhook receiver: adds pods, events and four metrics to each firing alert, asks the model for three lines, logs them with the raw alert in `summaries.log` |
| `prompts/summary.md` | The summary prompt and its three-line answer format |
| `compose.yaml` | Runs the summariser in `python:3.14.11-slim` on the Docker network `kind` |
| `connect.sh` | Applies `summariser-rbac.yaml` (a read-only identity), writes its token to `out/`, adds `webhook.yaml` |

You need the lab from `01-lab-setup` running: `../01-lab-setup/check.sh` should end with `All checks passed`.

## Ports

The rules half starts no service. The scripts read both APIs through the kind cluster's API server
(`kubectl get --raw`), on a random 127.0.0.1 port chosen by kind. The summariser listens
on port 9095, published on 127.0.0.1 only, for your checks with curl; Alertmanager reaches it by name,
`incident-lab-summariser:9095`, on the Docker network `kind`. To use the web pages, open the port-forwards from
`../01-lab-setup/README.md` in a second terminal and leave them running; both listen on
127.0.0.1 only:

```sh
kubectl --context kind-incident-lab -n monitoring port-forward svc/prometheus-server 9090:80
kubectl --context kind-incident-lab -n monitoring port-forward svc/prometheus-alertmanager 9093:9093
```

- Prometheus alerts page, port 9090: http://localhost:9090/alerts
- Alertmanager, port 9093: http://localhost:9093

If port 9090 is taken, use `19090:80` and open http://localhost:19090/alerts.

## Start: load the rules

```sh
cd course-labs/ai-assisted-incident-response/04-alerts
./load-rules.sh
```

If you see `permission denied`, the scripts lost their execute bit: run `bash load-rules.sh` (or `chmod +x *.sh` once).
Kubernetes takes a minute or two to copy the changed ConfigMaps into the pods, so the script waits. You should see:

```text
== step 1/3: add alert-rules.yaml to the prometheus release
release prometheus upgraded: the rules and routes are in its ConfigMaps
== step 2/3: wait for Prometheus and Alertmanager to reload (usually 1 to 2 minutes)
rule CheckoutHighErrorRate: for 2m, severity=page, health ok
rule CheckoutHighLatency: for 2m, severity=page, health ok
rule ShopPodRestarting: for 1m, severity=ticket, health ok
alertmanager: severity="page" goes to shop-oncall, everything else to shop-tickets
== step 3/3: check the rule file with promtool, inside the Prometheus pod
Checking /etc/config/alerting_rules.yml
 SUCCESS: 3 rules found
Rules loaded. Open the alerts page (see README.md) or run ./show-alerts.sh
```

A health of `unknown` only means the rule has not been evaluated yet. `FAILED: no Helm release prometheus` means the
lab is not set up or Docker is stopped. After you edit `alert-rules.yaml`, run `./load-rules.sh` again; a YAML mistake
stops `helm upgrade`, which names the line. If the rules never load, the script runs promtool on Prometheus's copy
before it gives up, and `FAILED:` names the rule to fix. A second run may still find the old rules: after a minute or
two, run it once more to check the new file.

## Check: break the app and watch

With the app healthy, every rule is inactive. Pick one fault:

```sh
./break.sh errors      # or slow, oom, env, image; ./break.sh alone prints the menu
```

| Fault | What changes | Rule that fires | What you should see |
| --- | --- | --- | --- |
| `errors` | payment gets `FAIL_PERCENT=50`: half of all charges answer 500, so checkout answers 502 | `CheckoutHighErrorRate` | Pending within about a minute, Firing about 2 minutes later; checkout logs `payment answered 500` |
| `slow` | payment gets `DELAY_MS=700`: every charge waits 0.7 s | `CheckoutHighLatency` | Pending within about a minute, Firing about 2 minutes later, with a value between 0.5 and 1 s |
| `oom` | cart's memory limit drops to 32Mi | `ShopPodRestarting`, and `CheckoutHighErrorRate` | both Firing within a few minutes: one fault, two alerts |
| `env` | checkout's `PAYMENT_URL` loses `http://` | `ShopPodRestarting`, and `CheckoutHighErrorRate` | as for `oom` |
| `image` | payment's image tag does not exist | `CheckoutHighErrorRate` | the pod never starts, so it never restarts: only the error rule fires |

Watch it on the alerts page: the group `shop` shows `inactive (3)` at first, then `pending (1)` and later `firing (1)`;
click a rule to see its alerts' labels, State, Active Since and Value. Or run `./show-alerts.sh` every 30 seconds.
While the rule is pending, the Alertmanager part prints `no alerts`; once it fires, you should see the alert with
`receiver shop-oncall` (or `shop-tickets` for `ShopPodRestarting`) and its summary, description and runbook_url.

Values and times differ on every run. `the cluster runs an older shop.py` means
your cluster was set up before the fault settings existed: run `../01-lab-setup/reset.sh` once.

## Stop: put the app back

```sh
../01-lab-setup/reset.sh
```

You should see `shop app reset: every Deployment matches shop/ again`. The alerts resolve after the next scrapes and
evaluations, and the rules stay loaded for the next lesson. To remove the rules and routes too, upgrade with the lab's
own values only:

```sh
helm upgrade prometheus prometheus-community/prometheus --version 31.2.0 --namespace monitoring \
  --kube-context kind-incident-lab --values ../01-lab-setup/monitoring-values.yaml
```

## AI summaries: the summariser

Start (rules loaded, Ollama running; with Docker Engine on Linux, do the Linux note below first):

```sh
./connect.sh                       # once; again after 24 hours, or after ./load-rules.sh
docker compose up -d summariser
docker compose logs summariser
```

`connect.sh` ends with `Connected.`. In the logs you should see (the series count varies):

```text
summariser: listening on port 9095, model llama3.2:3b
check kubernetes: ok, read-only access to namespace shop (4 pods)
check prometheus: ok, the query up returned 9 series
check ollama: ok, llama3.2:3b is pulled, at http://host.docker.internal:11434
```

`curl -s http://127.0.0.1:9095/healthz` prints `{"status": "ok"}`. If it goes wrong:

- `network kind declared as external, but could not be found`: the cluster is gone: run `../01-lab-setup/setup.sh`.
- `check kubernetes: FAILED` with `out/token` in it: run `./connect.sh`, then `docker compose restart summariser`.
- `check ollama: FAILED`: start Ollama. On Linux, see below.

Check: run `./break.sh errors`, then `tail -f summaries.log`. Within about 3 to 5 minutes (pending, firing,
Alertmanager's 10-second group wait, then the model) you should see an entry: a `| FIRING | CheckoutHighErrorRate`
header, the lines `Impact:`, `Likely cause:` and `First check:`, a `---` line with the model's time, and the raw
alert as JSON. `out/last-prompt.txt` is exactly what the model read: check each claim against it. A `WARNING:` line
means the answer broke the prompt's rules. After `../01-lab-setup/reset.sh`, a `RESOLVED` entry follows.

Nothing after 6 minutes? `./show-alerts.sh` should list the alert with `receiver shop-oncall`. If
`docker compose logs summariser` has no `received a firing notification` line, run `./connect.sh` again.

To test the receiver alone, post an alert by hand. It answers `{"status": "queued", "alerts": 1}`:

```sh
curl -s -X POST http://127.0.0.1:9095/alert -H 'Content-Type: application/json' -d '{"status": "firing",
  "receiver": "by-hand", "alerts": [{"status": "firing", "labels": {"alertname": "TestAlert", "namespace": "shop"}}]}'
```

**Linux with Docker Engine:** there `host.docker.internal` is the Docker bridge (`host-gateway`), not your machine's
127.0.0.1 as on Docker Desktop, so an Ollama on 127.0.0.1 cannot be reached. Rather than open your Ollama to the
network, run one for the summariser on the network `kind`, once, here:

```sh
docker run -d --name incident-lab-ollama --network kind --restart unless-stopped \
  -v incident-lab-ollama:/root/.ollama ollama/ollama:0.40.22
docker exec incident-lab-ollama ollama pull llama3.2:3b
echo 'OLLAMA_URL=http://incident-lab-ollama:11434' > .env
```

You should see the pull end with `success`. No port is published, so only containers on `kind` reach it; your own
Ollama still serves the other labs. With `.env`, every `docker compose up` here uses it, and `check ollama` ends
`at http://incident-lab-ollama:11434`. It needs a few GB of downloads and runs on the CPU only; pull any other `MODEL`
the same way. After the course: `docker rm -f incident-lab-ollama`, `docker volume rm incident-lab-ollama`, `rm .env`.
Do not set `OLLAMA_HOST=0.0.0.0` instead: Ollama has no password, so anyone on your network could use it unless
a firewall blocks port 11434.

Stop: `docker compose down -v` removes the container. `summaries.log` and `out/` stay for the next lesson. `out/token`
is a read-only key to your lab cluster, valid 24 hours: do not share it. `./load-rules.sh` removes the webhook.

## Runbook: CheckoutHighErrorRate

Each alert's `runbook_url` links to its section here: the written first steps for that alert.

More than 5% of the orders loadgen sends got a 5xx answer or no answer, for 2 minutes: shoppers cannot buy.

1. `kubectl get pods -n shop`: is any pod not `1/1 Running`?
2. `kubectl logs deployment/checkout -n shop --tail=20`: `cart unavailable`, `payment unavailable` or
   `payment answered 500` names the part that fails. If checkout itself is down, loadgen logs `checkout did not answer`.
3. Read that part's pods, events and logs (`kubectl describe pod -n shop -l app=<name>`), or run
   `../03-triage/triage.sh shop <name>` and check every claim with `../03-triage/verify.sh`.
4. In the lab, the fix is `../01-lab-setup/reset.sh`.

## Runbook: CheckoutHighLatency

The slowest 1 in 20 checkout requests took longer than 500ms, for 2 minutes: shoppers wait.

1. `kubectl get pods -n shop`, then `kubectl logs deployment/checkout -n shop --tail=20`: are orders still answered 200?
2. Checkout calls cart, then payment: `kubectl describe deployment payment -n shop` (and cart) prints the current pod
   template, not its history. Under `Environment:`, payment normally lists only `ROLE: payment`: a `DELAY_MS` or
   `FAIL_PERCENT` line is the change.
3. In the lab, the fix is `../01-lab-setup/reset.sh`.

## Runbook: ShopPodRestarting

A container in namespace `shop` restarted more than twice in 10 minutes: a crash loop or an OOM kill.

1. `kubectl get pods -n shop`: the RESTARTS column and STATUS (`CrashLoopBackOff`, `OOMKilled`).
2. `kubectl describe pod -n shop <pod>`: Last State, Reason and Exit Code (137 is a forced kill, often OOMKilled).
3. `kubectl logs <pod> -n shop --previous`: the last lines before the crash.
4. In the lab, the fix is `../01-lab-setup/reset.sh`.
