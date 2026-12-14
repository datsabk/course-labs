# 03-rag-evals: RAG Evals with promptfoo

Lesson: [RAG Evals with promptfoo: Retrieval and Faithfulness](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/rag-evals-with-promptfoo.html)

This folder contains the course's small Python RAG runbook bot (`bot.py`), four sample Markdown runbooks under `runbooks/`, and a promptfoo RAG evaluation suite (`rag.yaml`) that scores retrieval (`context-recall`, `context-relevance`), faithfulness (`context-faithfulness`), and answer relevance (`answer-relevance`) separately. Model and embedding calls run locally on `127.0.0.1:11434`.

| File | What it is |
| --- | --- |
| `bot.py` | Small Python runbook bot using keyword retrieval over `runbooks/` and Ollama `/api/chat` |
| `rag.yaml` | Promptfoo config running all four RAG assertions against `bot.py` |
| `runbooks/*.md` | Four local Markdown runbooks (`payment-worker`, `postgres-disk`, `nginx-503`, `redis-oom`) |
| `.gitignore` | Keeps `.promptfoo/`, `__pycache__/`, `.venv/`, and `results.json` out of Git |

## What you need

Complete [01-lab-setup](../01-lab-setup/README.md) first, then pull the local embedding model used by `answer-relevance`:

```sh
ollama pull nomic-embed-text
```

Verify Ollama responds on `127.0.0.1:11434` with `llama3.2:1b`, `qwen2.5:1.5b`, and `nomic-embed-text` in `ollama list`, and confirm Python 3.10+ and `promptfoo` `0.127.0` are installed.

## Ports

The Python runbook bot opens no port of its own and calls Ollama on `127.0.0.1`. `promptfoo view` listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and press `Ctrl+C` when done:

- **Port 11434 (`127.0.0.1:11434`):** Ollama API server serving `llama3.2:1b` (bot generator), `qwen2.5:1.5b` (judge), and `nomic-embed-text` (embeddings for `answer-relevance`).
- **Port 15500 (`*:15500` on demand):** promptfoo's local web viewer when you run `promptfoo view` (open `http://127.0.0.1:15500`).

## Start and run the RAG suite

Optional quick check of the Python bot directly from inside `03-rag-evals`:

```sh
python3 bot.py "How do I safely drain and restart payment-worker?"
```

Then run the promptfoo RAG suite:

```sh
promptfoo eval -c rag.yaml --no-cache
```

When the run finishes, you should see a terminal results table for the four test cases with separate pass or fail scores for `context-recall`, `context-relevance`, `context-faithfulness`, and `answer-relevance`, plus a summary footer at the bottom and at least one failing case (`Cache pod OOMKilled`) to investigate.

Inspect the retrieved context and per-metric assertion reasons in the browser on port `15500`:

```sh
promptfoo view --port 15500
```

Open `http://127.0.0.1:15500`. You should see each test's retrieved chunk (`context`), score breakdown, and the reason why `Cache pod OOMKilled` missed `redis-oom.md`.

## Stop and reset

- Press `Ctrl+C` in the terminal running `promptfoo view` to stop the web viewer.
- To clear promptfoo's cached responses without touching Ollama models, run `promptfoo cache clear` (promptfoo stores its response cache in `~/.promptfoo/cache` and eval history in `~/.promptfoo/promptfoo.db`, not in this lab folder):

```sh
promptfoo cache clear
```

## If it goes wrong

- **`Could not reach Ollama at http://127.0.0.1:11434`:** start Ollama (`ollama serve` or the desktop app) and confirm `curl -fsS http://127.0.0.1:11434/api/version` succeeds.
- **`answer-relevance` errors on missing embedding model:** run `ollama pull nomic-embed-text` and re-run `promptfoo eval -c rag.yaml --no-cache`.
- **Exit code `100` after `promptfoo eval`:** expected whenever any test fails (`Cache pod OOMKilled` is designed to fail retrieval on the starter keyword matcher).
