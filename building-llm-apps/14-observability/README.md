# 14-observability: logs, traces and token usage

Lesson: [Observe Your LLM App: Logs, Traces and Token Usage](https://abhishekkothari.in/courses/building-llm-apps/observe-your-llm-app.html)

The RAG app of `09-rag-app`, with a flight recorder. Every question you ask with `traced_ask.py` appends one JSON
line to `logs/app.jsonl`: a request id, the model, the prompt version, the ids of the retrieved chunks, the token
counts, the outcome and two timed spans, `retrieve` and `generate`. `summarize_logs.py` reads the file and prints
the request count, the latency, the time per span and the tokens per day.

| File | What it is |
| --- | --- |
| `traced_ask.py` | The app, observed. Flags: `--top-k`, `--model`, `--index`, `--log`, `--log-text`, `--otel`, `--otel-endpoint` |
| `observe.py` | `RequestTrace`: a request id, `span()` to time a step, `write()` for the JSON line; `otel_tracer()` for the optional upgrade |
| `summarize_logs.py` | The summary. Flags: `--log`, `--max-prompt-tokens` (default 1,500), `--daily-budget` (default 100,000) |
| `rag.py` | `embed()`, `chat()`, `retrieve()` as in `13-guardrails`; `chat()` also returns the token counts and `load_ms` |
| `index.py` | The index step of `10-citations`: the same 34 chunks of the handbook into `index.json` |
| `data/handbook/` | The six handbook files of the earlier labs |
| `requirements.txt` | `requests==2.34.2`, the same pin as the earlier labs |
| `requirements-otel.txt` | Optional: `opentelemetry-sdk==1.45.3` and `opentelemetry-exporter-otlp-proto-http==1.45.3` |
| `docker-compose.yml` | Optional: Jaeger 2.23.0, to see the spans in a browser |

**Ports:** the scripts call the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. The optional Jaeger publishes port 16686 (its UI) and port 4318 (OTLP over HTTP, where
`--otel` sends spans), both on 127.0.0.1 only. Without `--otel`, this lab opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with
`llama3.2:3b` and `nomic-embed-text` pulled. Docker is needed again only for the optional Jaeger.

## Start it

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 index.py data/handbook
```

You should see pip end with `Successfully installed`, then `Loaded 6 files from data/handbook and cut 34 chunks`,
`768 numbers each` and `Saved the chunks and their vectors to index.json`.

## Check it

### 1. Ask, and read the trace

```sh
python3 traced_ask.py 'What is the leave policy?'
```

You should see the request id, the ids of the four retrieved chunks, the answer, the token counts and a text
waterfall of the two spans. The id, the ranks, the wording and every number are illustrative:

```text
Question: What is the leave policy?
Request id: 7c2f9a41d3e84b0f9a6e51c2d8b7f034
Retrieved: 03-leave.md#0, 03-leave.md#89, 03-leave.md#1030, 03-leave.md#746

Answer from llama3.2:3b:
Full-time staff get 18 days of paid annual leave per year, plus 8 days of paid sick leave. ...

Tokens: 431 in, 62 out. Outcome: answered.

Spans, 6.89 s in all (one # is 0.17 s):
  retrieve  starts  0.00 s  takes  0.04 s  |#
  generate  starts  0.04 s  takes  6.84 s  |########################################

Appended 1 line to logs/app.jsonl
```

How to tell it worked: `logs/app.jsonl` has one more line, and `generate` takes almost all of the time. Run
`tail -n 1 logs/app.jsonl` to see the line itself. If the chat model had to be loaded first, `load_ms` in the line
is a few thousand and `generate` is slower; ask again and it drops.

### 2. A few more requests, then the summary

```sh
python3 traced_ask.py 'How many days of sick leave do I get?'
python3 traced_ask.py 'Who won the 2011 cricket World Cup?'
python3 summarize_logs.py
```

The cricket question is not in the handbook, so its outcome should be `refused` (the model replied `I do not know`).
You should see a summary like this, with illustrative numbers:

```text
Read 3 log lines from logs/app.jsonl

requests              3
outcomes              answered 2, refused 1
average latency       6.12 s
p95 latency           6.89 s
average retrieve      0.04 s
average generate      6.07 s
tokens in             1,240
tokens out            131
tokens per request    457

Tokens per day (UTC), budget 100,000:
  2026-12-03     3 requests      1,371 tokens    1.4%

Requests over 1,500 prompt tokens: none
```

With only a few requests, p95 is simply the slowest one (nearest rank, as in `12-latency-cost`).

### 3. A runaway prompt

```sh
python3 traced_ask.py 'What is the leave policy?' --top-k 34
python3 summarize_logs.py
```

`--top-k 34` sends every chunk of the handbook, as a bug in real code might. You should see tokens in jump to
roughly five times the usual, a longer `generate` span, and the request listed under
`Requests over 1,500 prompt tokens: 1` with its request id and `top_k 34`. Try
`python3 summarize_logs.py --daily-budget 3000` to see a day marked `<- over budget`.

### 4. Optional: the same spans in Jaeger

```sh
docker compose up -d
pip install -r requirements-otel.txt
python3 traced_ask.py 'What is the leave policy?' --otel
```

`docker compose ps` should show the `jaeger` service running. With `--otel`, the request id is the trace id, and the
script ends with `Sending 3 spans to http://localhost:4318/v1/traces (service handbook-assistant)` and a link. Open
http://localhost:16686, pick Service `handbook-assistant` and click Find Traces. You should see a trace `ask` with 3
spans: `ask`, then `retrieve` and `generate` under it, and on `generate` the attributes `gen_ai.usage.input_tokens`
and `gen_ai.usage.output_tokens`. The same id is in the newest line of `logs/app.jsonl`.

If Jaeger is not running, the answer and the log line still work; the exporter prints warnings, and the script can
take a few seconds longer to exit.

## Privacy

By default the log line holds `question_chars` and `answer_chars`, the sizes, not the text. `--log-text` adds the
question and the answer; use it only where your data policy allows it, because questions can hold names and other
personal data. Never log API keys, passwords or whole prompts by default. `logs/` is a plain folder that anyone with
access to your files can read.

## Stop it

The scripts exit by themselves. Type `deactivate` to leave the virtual environment, run `docker compose down` here
if you started Jaeger (its traces are in memory, so they go), and `docker compose stop` in `01-ollama-setup` when you
finish. Delete `logs/app.jsonl` to start a fresh log; `index.json` can be rebuilt with `python3 index.py data/handbook`.

## Common errors

- **`cannot connect to Ollama at http://localhost:11434`:** nothing answers on port 11434. Start the container in
  `01-ollama-setup` with `docker compose up -d`. The request is still logged, with `"outcome": "error"`.
- **`HTTP 404` with `not found`:** a model is not pulled. Run the `ollama pull` command the hint prints.
- **`index.json not found`:** run the index step first: `python3 index.py data/handbook`.
- **`logs/app.jsonl not found`** from `summarize_logs.py`: ask a question with `traced_ask.py` first.
- **`--otel needs the OpenTelemetry packages`:** run `pip install -r requirements-otel.txt` in the activated `.venv`.
- **`port is already allocated`** from `docker compose up -d`: another container uses port 16686 or 4318, for example
  a Jaeger from another course. Stop it, then try again.
