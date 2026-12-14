# 07-capstone: End-to-End LLMOps Pipeline

Lesson: [Capstone: An LLMOps Pipeline from Prompt to Production](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/capstone-llmops-pipeline-end-to-end.html)

This capstone chains every LLMOps stage in order on your laptop: baseline vs candidate prompt evals with `promptfoo`, a two-job CI quality gate run locally with `act`, version-tagged production tracing in Langfuse, asynchronous online evals with an independent local judge, golden dataset growth in `tests.yaml`, and a final scorecard comparing quality, latency, and illustrative cost.

| File | What it is |
| --- | --- |
| `capstone.sh` | Runs all six pipeline stages end to end, resetting cleanly to `v1` on each run |
| `bot.py` | Local RAG runbook bot (`llama3.2:1b`) with prompt loading and illustrative cost calculation |
| `test_bot.py` | Deterministic `unittest` suite checking query normalisation, prompt loading, and retrieval |
| `prompts/v1.txt` | Baseline verbose prompt (`topK: 2`, `numPredict: 180`) |
| `prompts/v2.txt` | Candidate concise prompt enforcing verbatim commands, paths, and safety rules (`topK: 1`, `numPredict: 90`) |
| `prompts/system.txt` | Active prompt read by `bot.py` and the CI gate |
| `baseline.yaml` | `promptfoo` config measuring `v1` before the change |
| `promptfooconfig.yaml` | `promptfoo` config measuring the active `prompts/system.txt` locally and in CI |
| `tests.base.yaml` | Frozen five-case starting eval suite |
| `tests.yaml` | Active eval dataset (starts at 5 cases; step 5 appends a 6th case from production traffic) |
| `.github/workflows/eval-gate.yml` | Two-job CI workflow (`unit-tests` then `eval-gate`) enforcing an `80%` threshold |
| `.actrc` | Configures `act` with `catthehacker/ubuntu:act-24.04` and `host.docker.internal:host-gateway` |
| `gate_report.py` | Checks `results-ci.json` against the threshold and prints failing cases |
| `trace_app.py` | Registers illustrative local prices, logs tagged `v2` traces to Langfuse, and writes their IDs to `trace_ids.json` (`langfuse==4.0.0`) |
| `score_and_grow.py` | Polls Langfuse for the traces in `trace_ids.json`, scores them (`qwen2.5:1.5b`), exports scrubbed failures to `failed_traces.jsonl`, and appends a pre-written case (`NEW_CASE_YAML`) to `tests.yaml` |
| `report.py` | Prints the final before-and-after scorecard across quality, latency, cost, and Langfuse scores |
| `runbooks/*.md` | Four local Markdown runbooks (`nginx-503`, `payment-worker`, `postgres-disk`, `redis-oom`) |
| `.env.example` | Dummy local Langfuse keys and Ollama settings matching `01-lab-setup` |
| `requirements.txt` | Pins `langfuse==4.0.0` |

## What you need

Start the shared lab stack from [01-lab-setup](../01-lab-setup/README.md) first:

- Docker running (`docker info` succeeds) and `act` installed (`act --version`)
- Ollama running on port `11434` with `llama3.2:1b` and `qwen2.5:1.5b` pulled
- Langfuse `4.97.0` healthy on port `3000` (`docker compose up -d` inside `01-lab-setup`)
- Node.js 22+, `promptfoo` `0.127.0`, Python 3.10+ with `venv`, and `curl`

## Ports

This folder opens no new listening ports of its own; it connects to the localhost-only ports started by `01-lab-setup`. If you launch `promptfoo view` manually, it listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and stop it with `Ctrl+C` when done:

- **Port 11434 (`127.0.0.1:11434` on host, `http://host.docker.internal:11434` inside `act`):** Ollama API server serving `llama3.2:1b` and `qwen2.5:1.5b`.
- **Port 3000 (`127.0.0.1:3000`):** Self-hosted Langfuse web UI and ingestion/metrics API.
- **Port 15500 (`*:15500`, optional):** `promptfoo view --port 15500` to browse `results-v1.json` or `results-v2.json` in a browser (open `http://127.0.0.1:15500`).

## Start and check

1. Keep Ollama bound to `127.0.0.1:11434` (as configured in `01-lab-setup`). Verify Ollama responds and both models are pulled:

```sh
curl -fsS http://127.0.0.1:11434/api/version
ollama list
```

On Linux, `act` defaults to host networking when a workflow has no `services:`, so `capstone.sh` automatically passes `--env OLLAMA_BASE_URL=http://127.0.0.1:11434` (and if you run `act pull_request` manually on Linux, pass `--env OLLAMA_BASE_URL=http://127.0.0.1:11434`).

2. From inside `course-labs/llmops-evals-observability-and-cost/07-capstone`, run the full pipeline (run `chmod +x capstone.sh` first if permission is denied):

```sh
./capstone.sh
```

On the first run, `./capstone.sh` creates `.venv`, installs `langfuse==4.0.0`, and takes roughly 1.5 to 3 minutes on a laptop CPU while running both local evals, the `act` CI workflow, four traced Langfuse requests, and online judge scoring.

When it succeeds, you should see:

- Step `[1/6]` and `[2/6]` completing local `promptfoo eval` runs for `v1` (`results-v1.json`) and `v2` (`results-v2.json`).
- Step `[3/6]` running `act pull_request` with `unit-tests` passing (`Ran 4 tests ... OK`) and `eval-gate` printing `GATE PASSED`.
- Step `[4/6]` printing four `version=v2` trace IDs sent to Langfuse.
- Step `[5/6]` scoring those traces (`online-quality`, `has-source-citation`, `safe-commands`) and printing `Dataset update: Added 'Valkey cache eviction stats check' (tests.yaml).`
- Step `[6/6]` printing `=== Capstone LLMOps Scorecard: v1 (Before) vs v2 (After) ===` with pass rate, average latency, token totals, illustrative cost, today's Langfuse summary, and `6 test case(s)` in `tests.yaml`.

3. Open `http://127.0.0.1:3000` (log in with `lab@example.com` / `labpassword` from `01-lab-setup`), open **Runbook Bot Lab > Traces**, and inspect the `version:v2` traces alongside their `online-quality` scores.

4. Re-check individual pieces any time:

```sh
.venv/bin/python -m unittest discover -s . -p "test_*.py" -v
.venv/bin/python report.py
```

## Stop and clean up

Restore the initial baseline state and remove generated result files when finished:

```sh
cp prompts/v1.txt prompts/system.txt
cp tests.base.yaml tests.yaml
rm -f results-v1.json results-v2.json results-ci.json failed_traces.jsonl trace_ids.json
```

To stop Langfuse without deleting your traces, run `docker compose down` inside `../01-lab-setup`.

If you temporarily widened `OLLAMA_HOST` on Linux for a bridged container setup, revert the `systemd` override (`sudo systemctl revert ollama && sudo systemctl restart ollama`) and remove the temporary firewall rule so port `11434` returns to `127.0.0.1` only.

## If it goes wrong

- **`Langfuse is not healthy at http://127.0.0.1:3000`:** run `docker compose up -d` in `../01-lab-setup` and wait for migrations to finish.
- **`act` fails at `curl -fsS .../api/version`:** confirm Ollama is running on `127.0.0.1:11434`. On Linux, `act` defaults to host networking, so pass `act pull_request --env OLLAMA_BASE_URL=http://127.0.0.1:11434` when running `act` manually (`capstone.sh` adds this automatically unless `ACT_OLLAMA_URL` is overridden). Only if you run `act` on a bridged Docker network (`--network bridge`), set `Environment="OLLAMA_HOST=0.0.0.0:11434"` via `sudo systemctl edit ollama` and `sudo systemctl restart ollama` (never run a second `ollama serve`, which fails with `address already in use`). Because `0.0.0.0` exposes Ollama's unauthenticated API to the network, block port `11434` from other hosts in your firewall allowing only the Docker bridge subnet (for example `172.17.0.0/16`), and revert both when finished (`sudo systemctl revert ollama && sudo systemctl restart ollama`).
- **Apple Silicon CPU architecture error under `act`:** run `act pull_request --container-architecture linux/amd64` manually to verify.
- **Missing model error:** pull the missing model with `ollama pull llama3.2:1b` or `ollama pull qwen2.5:1.5b`.
