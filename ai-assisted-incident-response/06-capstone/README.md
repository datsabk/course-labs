# 06-capstone: a timed incident drill, from alert to fix

Lesson: [Capstone: Run an AI-Assisted Incident from Alert to Fix](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/capstone-run-an-ai-assisted-incident.html)

`drill.sh` runs a fire drill with a stopwatch. It injects a surprise fault into the shop app, chosen at random from
the menu of `../04-alerts/break.sh` (`errors`, `slow`, `oom`, `env` or `image`), and does not tell you which. You
wait for the page, triage with the AI summary and the local model, check the evidence, fix the fault by hand and post
status updates. The drill times you from the moment the fault goes in (T+0:00):

| Lap | When the drill records it |
| --- | --- |
| detect | a page alert (`severity=page`) for namespace `shop` fires: its `startsAt` in Alertmanager |
| AI summary | the summariser appends a `FIRING` entry to `../04-alerts/summaries.log` |
| diagnose | you type the fault your evidence confirms, in the drill's terminal |
| recover | the start of the first 30 seconds in which fewer than 5% of loadgen's orders fail and at least 95% of checkout's answers take 0.5 s or less |

The only change the drill makes to the cluster is the fault. It reads Alertmanager and the `/metrics` of the
loadgen and checkout pods through the API server (`kubectl get --raw`), and never fixes anything itself.

| File | What it does |
| --- | --- |
| `drill.sh` | `./drill.sh` or `./drill.sh --no-ai`: checks that the lab is ready, then runs `drill.py` |
| `drill.py` | injects the fault, prints each lap, takes your diagnosis, watches for recovery, then saves the result |
| `watch.py` | what the drill reads: page alerts in Alertmanager, new entries in `summaries.log`, and the pods' order counters |
| `status.sh` | `./status.sh --draft` asks the local model for a status update; `./status.sh "text"` posts yours |
| `status.py` | the draft: the newest AI summary, your notes and the updates so far, redacted, with `prompts/status.md` |
| `prompts/status.md` | the status update prompt: three lines, Affected, Doing and Next update |

## Ports

This lab opens no port of its own. It uses what the earlier labs run, all on 127.0.0.1 only: Ollama's API on port
11434, the summariser from `../04-alerts` on port 9095, and the kind cluster's API server on the random port kind
chose. The Prometheus (port 9090) and Alertmanager (port 9093) port-forwards in `../01-lab-setup/README.md` are
optional: open them if you want the web pages during the drill.

## Before you start

The drill needs every earlier lab in place:

1. `../01-lab-setup/check.sh` ends with `All checks passed`.
2. The alert rules are loaded (`../04-alerts/load-rules.sh`), then the webhook (`../04-alerts/connect.sh`, again
   after 24 hours, when its token runs out).
3. The summariser runs: in `../04-alerts`, `docker compose up -d summariser`.

`drill.sh` checks all of this first. Each `FAILED:` line names the script that fixes it, for example
`FAILED: an earlier fault or fix is still in: cart. Run ../01-lab-setup/reset.sh first`, or
`FAILED: CheckoutHighErrorRate is still firing from before`, which goes away a few minutes after a reset.

## Start: run the drill

Use two terminals, both in this folder. In the first:

```sh
cd course-labs/ai-assisted-incident-response/06-capstone
./drill.sh
```

If you see `permission denied`, the scripts lost their execute bit: run `bash drill.sh` (or `chmod +x *.sh` once).
The drill itself asks no model. To use another model, start the summariser with it
(`MODEL=<name> docker compose up -d summariser` in `../04-alerts`) and run `MODEL=<name> ../03-triage/triage.sh ...`
and `MODEL=<name> ./status.sh --draft`, after pulling it with `ollama pull <name>`.

## Check: what you should see

For example (illustrative: the fault, times and the model's wording differ on every run, and output is trimmed):

```text
lab ready: shop healthy, rules and webhook loaded, summariser and Ollama answering
== T+0:00 (14:02:06Z) a surprise fault is in, and the stopwatch runs (ai drill)
== T+3:05 (14:05:11Z) DETECT: CheckoutHighErrorRate is firing, and you are paged
== T+3:41 (14:05:47Z) AI SUMMARY of CheckoutHighErrorRate, from ../04-alerts/summaries.log:
   Impact: Checkout fails 100% of orders in namespace shop: no shopper can buy.
   Likely cause: cart is OOM-killed and restarting [cart-7c9d8b6f5-k2x8q: CrashLoopBackOff, ...]
   First check: kubectl describe pod -n shop -l app=cart
oom
== T+6:20 (14:08:26Z) DIAGNOSE: oom is right. Fix it as the commander decides;
== T+7:21 (14:09:27Z) RECOVER: from here, loadgen's orders were answered again
== drill over. The fault was oom: cart's memory limit was cut to 32Mi, below its 40 MiB price cache
  stages: fault to detect 3:05, detect to diagnose 3:15, diagnose to recover 1:01
```

The page usually comes about 3 minutes after the fault: the rule waits for its `for: 2m`. The summary follows
within a minute or so. `oom` is the line you typed. A wrong diagnosis prints `... is not the fault` and the clock
keeps running; typing anything before the page prints `no page yet`.

After the page, a `still watching the orders` line comes once a minute and says what the drill waits for:

- `checkout or loadgen has no ready pod`: nothing to read counters from. Normal while a fault keeps checkout from
  starting, and for a few seconds while a fix rolls out. If it stays after your fix, look at `kubectl get pods -n shop`.
- `not enough orders seen yet`: under 30 seconds of counts from the same pods. A new pod or a restarted container
  starts its counters from 0, so the 30-second window starts again: a fix that replaces pods only delays `RECOVER`.
- counts, such as `15 of 30 orders failed, 30 of 30 checkout answers took 0.5 s or less`: the last 30 seconds.
  `RECOVER` needs at least 10 orders, under 5% failed and 95% within 0.5 s. If they stay bad, the fix did not take.

In your second terminal, work the incident:

1. **Triage.** Read the AI summary, then run the runbook's steps (`../04-alerts/README.md`) or
   `../03-triage/triage.sh shop <app>` for the app it names, and check the answer with `../03-triage/verify.sh`.
   Confirm the cause with a check of your own, such as `kubectl describe pod -n shop -l app=<app>`.
2. **Note.** Write what you see, run and decide: `../05-postmortem/note.sh "describe: cart OOMKilled, exit 137"`.
3. **Communicate.** `./status.sh --draft` prints a draft update and posts nothing. Check every word against your
   notes, then post your own: `./status.sh "Affected: ... Doing: ... Next update: by 14:20Z"`. You should see
   `posted:` and the line, now in `status.txt` and in `../05-postmortem/notes.txt`.
4. **Diagnose.** In the drill's terminal, type the fault: `errors`, `slow`, `oom`, `env` or `image`.
5. **Mitigate.** Make the fix the incident commander chooses, by hand:

| Fault | A targeted fix |
| --- | --- |
| `errors` | `kubectl set env deployment/payment -n shop FAIL_PERCENT-` |
| `slow` | `kubectl set env deployment/payment -n shop DELAY_MS-` |
| `oom` | `kubectl set resources deployment/cart -n shop --limits=memory=128Mi --requests=memory=64Mi` |
| `env` | `kubectl set env deployment/checkout -n shop PAYMENT_URL=http://payment:8080` |
| `image` | `kubectl set image deployment/payment -n shop app=python:3.14.11-slim` |

`VARIABLE-` removes a variable, and payment then uses its default of 0. `../01-lab-setup/reset.sh` also works, as the
lab's rollback, but it replaces every pod and their logs go with them: collect your evidence first.

A targeted fix ends the outage, so `RECOVER` comes, but it leaves the Deployment on the `Recreate` strategy the fault
set. The next drill refuses to start until `../01-lab-setup/reset.sh` puts it back (see "Stop" below).

6. **Confirm and close.** The drill prints `RECOVER` and the summary of your times. Post a last status update.

## Compare: with and without AI

Every drill appends one line to `results.txt`, such as
`2026-12-13T14:02:06Z mode=ai fault=oom detect=3:05 summary=3:41 diagnose=6:20 recover=7:21 wrong=0`, and the drill
ends by printing the average time from detect to diagnose for each mode. For a drill without AI:

```sh
./drill.sh --no-ai
```

The summary stays hidden (`an AI summary was written: hidden in a --no-ai drill`). Triage with kubectl and the
runbook only: no `triage.sh`, and no peeking at `summaries.log`. One drill of each is not a fair test: the faults
differ, and the second drill benefits from the first. Run each mode a few times before you draw a conclusion.

## Stop: put the shop back, then the postmortem

```sh
../01-lab-setup/reset.sh
```

You should see `shop app reset`. Do this after every drill, even after a targeted fix: the fault left its Deployment
on the `Recreate` strategy, and the next drill refuses to start until it is back. Then wait for the `RESOLVED` entry
in `../04-alerts/summaries.log` (within about 5 minutes) and draft the postmortem in `../05-postmortem`:

```sh
cd ../05-postmortem
./draft.sh
```

The event list holds the drill's laps, your notes and your status updates. Review the drafts for accuracy and blame,
as its README shows. Ctrl+C stops a drill early; the fault stays in, so run `../01-lab-setup/reset.sh`. To clear this
folder's records: `rm -rf out status.txt results.txt` (keep `results.txt` if you want to compare later drills).
