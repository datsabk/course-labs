# 03-triage: triage a broken pod with the local model, then check its answer

Lessons:
[Triage Pod Failures with a Local LLM and kubectl](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/triage-pod-failures-with-a-local-llm.html)
(`triage.sh`) and
[Check the AI Diagnosis: Evidence Before Action](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/check-the-ai-diagnosis.html)
(`verify.sh`)

`triage.sh` does what an on-call engineer does in the first minutes, in three steps, and changes nothing in the
cluster:

1. **Collect**: read-only kubectl commands save the pod status, the app's ReplicaSets (its recent changes),
   `kubectl describe pod`, the pod's events and the logs of its current and previous runs.
2. **Bundle**: `bundle.py` redacts every file with `redact.py` (the rules of lesson 7), trims each block and labels
   it, in the context bundle layout of lesson 4, and keeps the whole bundle under 12,000 characters.
3. **Ask**: `ask.py` puts the bundle into `prompts/triage.md` (the triage prompt of lesson 6, asking for exactly
   three ranked hypotheses) and sends it to the local model, then prints the answer.

You need the lab from `01-lab-setup` running (`../01-lab-setup/check.sh` ends with `All checks passed`) and one
fault from `02-break-app` injected.

| File | What it does |
| --- | --- |
| `triage.sh` | `./triage.sh NAMESPACE APP`: runs the three steps; APP names the Deployment and its `app=` label |
| `bundle.py` | redacts, trims and labels the raw evidence into `out/APP/bundle.txt` |
| `redact.py` | the redaction rules: lesson 7's six, plus one for `{"password":"..."}` in JSON |
| `ask.py` | sends the prompt to Ollama's `/api/chat` with `temperature` 0 and an 8,192-token `num_ctx` |
| `prompts/triage.md` | the triage prompt; the bundle goes under its `=== EVIDENCE ===` line |
| `verify.sh` | `./verify.sh [APP]`: checks the newest answer (or the one in `out/APP/`) against its bundle, claim by claim |
| `verify.py` | finds each quoted evidence line in the bundle, flags names and numbers the bundle never mentions, and labels each suggested check read-only or a change |

## Ports

This lab opens no port of its own. It uses two that the lab setup already runs, both on 127.0.0.1 only:
Ollama's API on port 11434, and the kind cluster's API server on the random port kind chose. To check a claim
against a metric, open the Prometheus port-forward on port 9090 from `../01-lab-setup/README.md`.

## Start: break the app, then triage it

```sh
cd course-labs/ai-assisted-incident-response/03-triage
../02-break-app/break.sh oom      # cart gets a 32Mi memory limit
# wait about a minute, so cart crashes and restarts a few times
./triage.sh shop cart
```

If you see `permission denied`, the script lost its execute bit: run `bash triage.sh shop cart` instead.
To use another model, run `MODEL=<name> ./triage.sh shop cart` after pulling it with `ollama pull <name>`.

## Check: what you should see

Three steps, each starting with `== step`, then the model's answer. Your pod name, sizes, timing and the model's
wording differ (output trimmed):

```text
== step 1/3: collect evidence for deployment/cart in namespace shop (read-only)
collected: pod status, ReplicaSets, describe, and events and logs of: cart-6f8d9b7c5-x7k2m
== step 2/3: redact, trim and label the evidence bundle
redacted: 1 value ([IP] x1)
bundle: out/cart/bundle.txt, 3,912 characters, about 978 tokens (budget 12,000 characters)
== step 3/3: ask llama3.2:3b with prompts/triage.md (a small model can take a minute)
H1: The cart container is OOM-killed because revision 2 cut its memory limit to 32Mi.
    Evidence: [POD DETAILS] "Reason:       OOMKilled"
...
answer saved to out/cart/answer.txt (llama3.2:3b, 24 s)
```

For the OOM fault, H1 should name the low memory limit and quote a line you can find in `out/cart/bundle.txt`
(for example with `grep -n OOMKilled out/cart/bundle.txt`). For the other faults:

| Fault | Command | The cause H1 should name, and where its evidence is |
| --- | --- | --- |
| `env` | `./triage.sh shop checkout` | `PAYMENT_URL` has no `http://`: the ERROR line in the previous run's LOGS, the change in RECENT CHANGES |
| `oom` | `./triage.sh shop cart` | the 32Mi memory limit: `OOMKilled` and exit code 137 in POD DETAILS, the change in RECENT CHANGES |
| `image` | `./triage.sh shop payment` | the tag `python:3.14.11-slimm` does not exist: the `Failed` event in EVENTS, the change in RECENT CHANGES |

A model does not always rank the right cause first. That is a finding about the model, not a broken lab: compare its
quotes with the bundle, and see what evidence it used.

Everything a run wrote is in `out/APP/`: `raw/` (what kubectl printed), `bundle.txt` (what the model read, inside
`prompt.txt`) and `answer.txt`.

`bundle.py` trims the bundle by itself. Over the 12,000-character budget, it keeps the newest 20, then 10, then 5
lines of each log run; if the bundle is still too big, it cuts the end and adds `[bundle cut at 12000 characters]`.
To change this, edit the constants at the top of `bundle.py`: `BUDGET` (characters), `EVENT_LINES` (events per pod),
`DESCRIBE_LINES` and `LOG_STEPS` (log lines per run). A much bigger `BUDGET` also needs a bigger `num_ctx` (the
context window, in tokens) in `ask.py`, so that the prompt, the bundle and the answer still fit.

`FAILED:` lines name the problem: `cannot find deployment/...` means the lab is down or the name is wrong (the app is
`cart`, `checkout`, `payment` or `loadgen`); `Ollama is not answering on port 11434` means Ollama is not running;
`Ollama answered 404` means the model is not pulled (`ollama list`).

## Verify: check the answer, claim by claim

After a triage run, check every claim against the bundle the model read:

```sh
./verify.sh          # the newest run; or ./verify.sh cart for out/cart/
```

It runs no command and changes nothing. You should see each hypothesis followed by `FOUND` and the bundle line
(with its block and line number) that holds its quote, or `NO EVIDENCE` where the model quoted nothing or quoted a
line that is not in the bundle. `NOT IN BUNDLE` lists names and numbers in a claim, such as `143` or a pod name,
that the bundle never mentions. Each suggested check is labelled `read-only: run it yourself` or
`CHANGES THE CLUSTER`. For example (trimmed; your lines differ):

```text
== 3 claims in out/cart/answer.txt, checked against out/cart/bundle.txt
H1  The cart container is OOM-killed because revision 2 cut its memory limit to 32Mi.
    FOUND          [POD DETAILS] line 44: Reason:       OOMKilled
    check          kubectl describe pod -n shop -l app=cart  ->  read-only: run it yourself
...
== 2 of 3 claims have an evidence line in the bundle, 1 NO EVIDENCE
saved to out/cart/verify.txt
```

`FOUND` only means the line exists: read it and decide whether it supports the claim. Then run the read-only checks
yourself, fix the fault by hand, and confirm recovery, as the lesson shows. The lesson keeps your results in
`notes.txt` in this folder. `FAILED: no triage run found in out/` means you need `./triage.sh` first; on
`permission denied`, run `bash verify.sh`.

## Stop: put the app back

```sh
../01-lab-setup/reset.sh
rm -rf out notes.txt        # optional: the saved bundles, answers, checks and your notes
```

You should see `shop app reset` and every pod back at `1/1 Running`. Reset after each fault, before you inject the
next one. Reset deletes and recreates the Deployments, and their ReplicaSets with them, so revision numbers start
again at 1: triage an app you have not broken since the reset (or `loadgen`), and RECENT CHANGES shows only revision 1
and `no earlier revision`. The `out/` folder holds only text files on your machine; delete it whenever you like.
