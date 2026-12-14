# 05-optimise: Cut LLM Latency and Cost with Caching and Routing

Lesson: [Cut LLM Latency and Cost: Caching and Smaller Models](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/cut-llm-latency-and-cost.html)

This lab compares three versions of the local runbook assistant (`bot.py`) against the same six-case eval suite (`tests.yaml`):

1. **Baseline (`baseline.yaml`):** sends every question to `qwen2.5:1.5b` with a verbose system prompt, `topK: 2` runbooks, uncapped output, and no response cache.
2. **Cached + trimmed (`cached.yaml`):** adds normalised response caching (`.cache/`), a concise prompt, `topK: 1`, and `num_predict: 100`.
3. **Routed + cached (`routed.yaml`):** adds a difficulty router that sends short single-runbook lookups to `llama3.2:1b` and reserves `qwen2.5:1.5b` for multi-part or causal questions.

| File | What it is |
| --- | --- |
| `bot.py` | Local RAG runbook bot with normalised file cache, concise/verbose prompts, `num_predict`, and difficulty routing |
| `tests.yaml` | Six eval cases (two easy, two hard, two repeated lookups with varied casing/whitespace) |
| `baseline.yaml` | promptfoo config for the unoptimised baseline |
| `cached.yaml` | promptfoo config with response caching, concise prompt, `topK: 1`, and `numPredict: 100` |
| `routed.yaml` | promptfoo config adding difficulty routing between `llama3.2:1b` and `qwen2.5:1.5b` |
| `compare.sh` | Runs all three promptfoo suites sequentially (`-j 1 --no-cache`) and prints the comparison |
| `summarize.py` | Aggregates pass rate, latency, token counts, cache hits, and illustrative USD cost from the three JSON outputs |
| `runbooks/*.md` | Four local Markdown runbooks (`payment-worker`, `postgres-disk`, `nginx-503`, `redis-oom`) |
| `.gitignore` | Keeps `.cache/`, `.promptfoo/`, `__pycache__/`, and `results-*.json` out of Git |

## What you need

Start Ollama from [01-lab-setup](../01-lab-setup/README.md) first:

- Python 3.10 or newer (uses standard library modules only; no extra `pip` packages needed)
- `promptfoo` `0.127.0` installed globally
- Ollama running on `127.0.0.1:11434` with `llama3.2:1b` and `qwen2.5:1.5b` pulled

## Ports

This lab opens no listening ports of its own; all model calls go to `127.0.0.1:11434`. If you launch `promptfoo view`, it listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and stop it with `Ctrl+C` when done:

- **Port 11434 (`127.0.0.1:11434`):** Ollama API server (`/api/chat`) serving `llama3.2:1b` and `qwen2.5:1.5b`.
- **Port 15500 (`*:15500`, optional):** `promptfoo view --port 15500` if you inspect results in the browser (open `http://127.0.0.1:15500`).

## Start and check

Check that Ollama responds on port `11434` and both models are present:

```sh
curl -fsS http://127.0.0.1:11434/api/version
ollama list
```

From inside `course-labs/llmops-evals-observability-and-cost/05-optimise`, run the full comparison script (if you see permission denied, run `chmod +x compare.sh` first):

```sh
./compare.sh
```

Wait for all three runs to finish (roughly 45 to 120 seconds on a laptop CPU). When it completes, you should see a summary table showing `baseline`, `cached+trimmed`, and `routed+cached` side by side with:

- Pass rate for each mode (for example `6/6 (100.0%)`)
- Average latency and total time dropping across stages
- Input/output token totals falling (with `2` cache hits reporting `0` model tokens)
- Estimated cost using the illustrative lesson 12 rates

You can also test a single request directly in your terminal to watch a cold miss turn into a warm cache hit:

```sh
rm -rf .cache
python3 bot.py --mode routed "How do I reload payment-worker?"
python3 bot.py --mode routed "how do i reload payment-worker"
```

On the first call, you should see `Model: llama3.2:1b (routed-easy) | Cache hit: False` with full latency and token counts; on the second call, you should see `Cache hit: True`, `0 in, 0 out` tokens, and single-digit millisecond latency.

## Stop and clean up

Remove generated cache and result files when done:

```sh
rm -rf .cache results-*.json
```

## If it goes wrong

- **`Ollama is not reachable at http://127.0.0.1:11434`:** open the Ollama desktop app or run `ollama serve` in another terminal.
- **`model 'qwen2.5:1.5b' not found` or `llama3.2:1b` missing:** run `ollama pull llama3.2:1b` and `ollama pull qwen2.5:1.5b`.
- **`promptfoo is not installed`:** run `../01-lab-setup/setup.sh` or `npm install -g promptfoo@0.127.0`.
- **Cache hits show 0:** confirm you ran `./compare.sh` (which passes `-j 1` so queries run in order and warm `.cache/` before the repeated queries run).
