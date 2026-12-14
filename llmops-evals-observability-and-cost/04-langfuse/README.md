# 04-langfuse: Trace LLM Calls and Track Costs with Langfuse

Lessons:
- [Trace LLM Calls with Langfuse: Prompts, Tokens, Latency](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/trace-llm-calls-with-langfuse.html)
- [LLM Cost Tracking and Budgets per Feature and User](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/llm-cost-tracking-and-budgets.html)
- [Monitor LLM Quality in Production with Online Evals](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/monitor-llm-quality-in-production.html)

This folder instruments the Python runbook assistant (`app.py`) with the Langfuse Python SDK so every request records a full trace: a retrieval span (`retrieve-runbooks`), an LLM generation (`ollama-chat`) with prompt, completion, and token counts, and a formatting span (`format-response`), tagged by `feature`, `user`, and `environment`. It also includes scripts to score recent traces with online evals (`score-traces.sh`) and record thumbs-up/down user feedback (`record_feedback.py`). Everything runs locally on `127.0.0.1`.

| File | What it is |
| --- | --- |
| `app.py` | CLI runbook bot instrumented with `langfuse` (`start_as_current_observation`, `propagate_attributes`, `usage_details`, `flush`) |
| `set_prices.py` | Registers illustrative local model prices in Langfuse (`POST /api/public/models`) |
| `traffic.sh` | Registers prices and sends 6 tagged requests across 3 features, 3 users, and 2 environments |
| `check_budgets.py` | Queries `GET /api/public/v2/metrics` to compare today's spend per feature and per user against illustrative budgets |
| `score_traces.py` | Samples recent `runbook-ask` observations from `GET /api/public/v2/observations`, runs deterministic + Ollama judge checks, attaches scores via `create_score`, and exports failures |
| `score-traces.sh` | Generates sample traffic if needed and runs `score_traces.py` |
| `record_feedback.py` | Attaches thumbs-up (`1`) or thumbs-down (`0`) `user-feedback` boolean scores to a `trace_id` |
| `requirements.txt` | Pinned `langfuse==4.0.0` Python SDK dependency |
| `.env.example` | Dummy local Langfuse keys (`pk-lf-lab-public-key`, `sk-lf-lab-secret-key`) and localhost URLs |
| `runbooks/*.md` | Four local Markdown runbooks (`payment-worker`, `postgres-disk`, `nginx-503`, `redis-oom`) |
| `.gitignore` | Keeps `.env`, `.venv/`, `__pycache__/`, and `*.jsonl` out of Git |

## What you need

Start the services from [01-lab-setup](../01-lab-setup/README.md) first, and verify both Ollama and Langfuse respond locally:

- Python 3.10 or newer with `venv` and `pip`
- Ollama running on `127.0.0.1:11434` with `llama3.2:1b` and `qwen2.5:1.5b` pulled
- Langfuse running on `127.0.0.1:3000` (from `01-lab-setup`)

## Ports

`app.py` is a short-lived CLI script that opens no listening port of its own; it sends traces and model requests over localhost:

- **Port 3000 (`127.0.0.1:3000`):** Langfuse web UI (`http://127.0.0.1:3000`) and OpenTelemetry ingestion endpoint (`/api/public/otel`).
- **Port 11434 (`127.0.0.1:11434`):** Ollama API server (`/api/chat`) serving `llama3.2:1b` and `qwen2.5:1.5b`.

## Start and set up

From inside `course-labs/llmops-evals-observability-and-cost/04-langfuse`:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Check that Langfuse answers on port `3000` and Ollama answers on port `11434`:

```sh
curl -fsS "http://127.0.0.1:3000/api/public/health?failIfDatabaseUnavailable=true"
curl -fsS http://127.0.0.1:11434/api/version
```

## Run and check

Send a question through the instrumented bot:

```sh
python app.py --ask "How do I restart the payments service?"
```

When it finishes, you should see the trace ID, `Model: llama3.2:1b`, `Sources: payment-worker.md`, input/output/total token counts, and the formatted answer printed in your terminal.

Run a second request with the slightly larger `qwen2.5:1.5b` model so you have two traces to compare:

```sh
python app.py --model qwen2.5:1.5b --ask "Why is nginx returning HTTP 503 during checkout spikes?"
```

Open `http://127.0.0.1:3000` in your browser, sign in with `lab@example.com` and `labpassword` if prompted, open the **Runbook Bot Lab** project, and click **Tracing** (or **Traces**). You should see a new `runbook-ask` trace with:

- A `retrieve-runbooks` span showing the query and matched `payment-worker.md` context.
- An `ollama-chat` generation showing the full system/user prompt, the model completion, input and output token counts, and the longest latency bar on the timeline.
- A `format-response` span showing the cleaned answer with `[Source: payment-worker.md]`.

### Cost tracking: price local models, send tagged traffic, and check budgets

Register illustrative token prices for `llama3.2:1b` and `qwen2.5:1.5b`, then run `traffic.sh` (if you see permission denied, run `chmod +x traffic.sh` first):

```sh
./traffic.sh
```

You should see `set_prices.py` register the two local models and `app.py` print six traced runs tagged with `feature:triage`, `feature:summary`, and `feature:postmortem` across users `alice`, `bob`, and `carol`. Open `http://127.0.0.1:3000`, enter **Runbook Bot Lab**, and inspect:

- **Dashboards** (create a custom widget summing **Total Cost** and **Total Tokens** grouped by **Tags**, or view **Home** filtered by **Environment** `prod` vs `staging`): you should see cost and token totals split by `feature:triage`, `feature:summary`, and `feature:postmortem`.
- **Users**: you should see `alice`, `bob`, and `carol` listed with their trace counts, tokens, and illustrative USD totals.

To compare today's spend against illustrative daily and per-user budgets from the command line, run:

```sh
python check_budgets.py
```

You should see per-feature totals (including cost per request) and per-user totals marked `OK` or `ALERT`.

### Online evals: score recent traces and attach user feedback

Run `score-traces.sh` to sample recent `runbook-ask` traces from Langfuse, score them with deterministic checks (`has-source-citation`, `safe-commands`) and an Ollama judge (`online-quality`), and report how many fell below threshold `0.80` (run `chmod +x score-traces.sh` first if permission is denied):

```sh
./score-traces.sh
```

If no recent traces exist yet, the script runs `./traffic.sh` automatically first. When it finishes, you should see one row per scored trace (`quality`, `source`, `safe`, `judge`), a summary line showing how many fell below `0.80`, and scores attached to those traces under **Traces** and **Evaluation > Scores** in `http://127.0.0.1:3000`. Traces generated by `qwen2.5:1.5b` automatically switch to `llama3.2:1b` as the judge so no model grades its own reply. Any trace below threshold is also written to `failed_traces.jsonl`.

To attach thumbs-up or thumbs-down user feedback to any trace ID, run:

```sh
python record_feedback.py --trace-id <TRACE_ID> --thumb down --comment "Missed drain step"
```

You should see `Recorded user-feedback=0 (down) on trace <TRACE_ID>.`, and `user-feedback` appears on that trace in Langfuse.

## Stop and clean up

- Leave the Python virtual environment when done: `deactivate`.
- To pause Langfuse without deleting your traces, run `docker compose down` inside `../01-lab-setup`.
- To wipe traces and start fresh, run `./reset.sh` inside `../01-lab-setup`.

## If it goes wrong

- **`Missing LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY`:** run `cp .env.example .env` inside `04-langfuse`.
- **`Could not reach Langfuse at http://127.0.0.1:3000`:** start Langfuse in `../01-lab-setup` with `docker compose up -d` and wait for `/api/public/health` to return `OK`.
- **`Could not reach Ollama at http://127.0.0.1:11434`:** open the Ollama app or run `ollama serve`.
- **`qwen2.5:1.5b` model not found when running `score-traces.sh`:** run `ollama pull qwen2.5:1.5b` or pass `--judge-model llama3.2:1b`.
- **Trace does not appear in the UI immediately:** check that `app.py` exited cleanly (so `langfuse.flush()` ran) and click the refresh button in the Langfuse **Traces** view.
