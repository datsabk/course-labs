# 02-promptfoo: Eval Suites and Side-by-Side Comparisons

Lessons:
- [Your First Eval Suite with promptfoo, Step by Step](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/first-eval-suite-with-promptfoo.html)
- [Compare Prompts and Models Side by Side with promptfoo](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/compare-prompts-and-models-with-promptfoo.html)

This folder holds the promptfoo eval configs for an SRE runbook assistant. `promptfooconfig.yaml` evaluates one prompt template against `llama3.2:1b`, and `compare.yaml` runs a 2×2 matrix comparing two prompt templates (`v1.txt` and `v2.txt`) against both local Ollama models (`llama3.2:1b` and `qwen2.5:1.5b`). Model calls run locally on `127.0.0.1:11434`.

| File | What it is |
| --- | --- |
| `promptfooconfig.yaml` | Starter eval config: `prompts`, `providers`, `defaultTest` judge, and four `tests` |
| `compare.yaml` | Matrix comparison config: two labelled prompts (`v1-baseline`, `v2-strict`) × two labelled models |
| `prompts/v1.txt` | Starter prompt template using the `{{question}}` variable |
| `prompts/v2.txt` | Stricter prompt template forbidding Markdown JSON fences and unsafe commands |
| `.gitignore` | Keeps generated `results.json` output out of Git |

## What you need

Complete [01-lab-setup](../01-lab-setup/README.md) first so that:

- Ollama is running on `127.0.0.1:11434` with both `llama3.2:1b` and `qwen2.5:1.5b` pulled.
- `promptfoo` `0.127.0` is installed (`promptfoo --version`).

## Ports

Ollama binds `127.0.0.1` only. `promptfoo view` listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and press `Ctrl+C` when done:

- **Port 11434 (`127.0.0.1:11434`):** Ollama API server serving `llama3.2:1b` (candidate) and `qwen2.5:1.5b` (judge).
- **Port 15500 (`*:15500` on demand):** promptfoo's local web viewer when you run `promptfoo view` (open `http://127.0.0.1:15500`).

## Start and run the eval

From inside `02-promptfoo`:

```sh
promptfoo eval -c promptfooconfig.yaml
```

When the run finishes, you should see a terminal results table with one row per test case, `[PASS]` or `[FAIL]` markers in the model column, and a summary footer listing `Successes`, `Failures`, `Errors`, and `Pass Rate` at the bottom.

## Change the prompt and check again

Edit `prompts/v1.txt` to tighten the instructions (for example, tell the model to output raw JSON with no Markdown fences when JSON is requested), then force a fresh run without cached answers:

```sh
promptfoo eval -c promptfooconfig.yaml --no-cache
```

To inspect full outputs, assertion reasons, and earlier runs side by side in your browser on port `15500`:

```sh
promptfoo view --port 15500
```

Open `http://127.0.0.1:15500` (or `http://localhost:15500`). You should see a grid comparing your latest run and earlier runs.

## Compare two prompts and two models side by side

If you edited `prompts/v1.txt` earlier, restore the starter baseline first so `v1-baseline` differs from `v2-strict`, then run the 2×2 matrix (`v1-baseline` and `v2-strict` across `llama3.2-1b` and `qwen2.5-1.5b`):

```sh
git checkout -- prompts/v1.txt
promptfoo eval -c compare.yaml --no-cache
promptfoo view --port 15500
```

Open `http://127.0.0.1:15500` and enable **Inference Details** (latency and tokens) under **Table Settings**. You should see four candidate columns side by side for each test case, with pass rates, response latencies in milliseconds, and prompt/completion token counts for every cell.

## Stop and reset

- Press `Ctrl+C` in the terminal running `promptfoo view` to stop the web viewer.
- To clear promptfoo's cached responses without touching Ollama models, run `promptfoo cache clear` (promptfoo stores its response cache in `~/.promptfoo/cache` and eval history in `~/.promptfoo/promptfoo.db`, not in this lab folder):

```sh
promptfoo cache clear
```

## If it goes wrong

- **`ECONNREFUSED 127.0.0.1:11434` or model not found:** start Ollama (`ollama serve` or the desktop app) and verify `llama3.2:1b` and `qwen2.5:1.5b` appear in `ollama list`.
- **Exit code `100` after `promptfoo eval`:** this is normal when at least one assertion fails (`Failures` is greater than `0`), not a crash.
- **The `llm-rubric` row shows an `Error`:** small local judge models can occasionally emit malformed JSON; re-run with `--no-cache` or inspect the raw judge reply in `promptfoo view`.
