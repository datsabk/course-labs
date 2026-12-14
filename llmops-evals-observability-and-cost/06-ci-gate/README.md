# 06-ci-gate: LLM Eval Quality Gate in CI

Lesson: [An LLM Eval Quality Gate in CI That Fails Bad PRs](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/llm-eval-quality-gate-in-ci.html)

This lab runs a two-job GitHub Actions workflow (`unit-tests` followed by `eval-gate`) locally on your laptop with `act`. You first watch a bad prompt pass the deterministic unit tests and then fail the promptfoo quality gate because its pass rate drops below `80%`.

| File | What it is |
| --- | --- |
| `.github/workflows/eval-gate.yml` | GitHub Actions workflow with `unit-tests` and `eval-gate` (`needs: unit-tests`) triggered on `pull_request` |
| `.actrc` | Maps `ubuntu-24.04` to `catthehacker/ubuntu:act-24.04` and adds `host.docker.internal:host-gateway` |
| `bot.py` | Local RAG runbook bot reading `prompts/system.txt` and `runbooks/*.md` |
| `test_bot.py` | Deterministic `unittest` suite checking query normalisation, prompt loading, and runbook retrieval |
| `promptfooconfig.yaml` | promptfoo configuration pointing at `file://bot.py` and `file://tests.yaml` |
| `tests.yaml` | Five frozen runbook eval cases with exact `contains` and `not-contains` assertions |
| `gate_report.py` | Parses `results.json`, prints failing cases, writes `$GITHUB_STEP_SUMMARY`, and exits `1` below `80%` |
| `prompts/good.txt` | Baseline prompt that instructs the model to copy exact commands, paths, and config keys |
| `prompts/worse.txt` | Regressed prompt that bans quoting commands, flags, paths, or config keys |
| `prompts/system.txt` | Active prompt read by `bot.py` (starts equal to `prompts/good.txt`) |
| `worse-prompt.sh` | Copies `prompts/worse.txt` over `prompts/system.txt` to simulate a bad pull request |
| `restore-prompt.sh` | Copies `prompts/good.txt` back over `prompts/system.txt` |
| `runbooks/*.md` | Four local Markdown runbooks (`payment-worker`, `postgres-disk`, `nginx-503`, `redis-oom`) |
| `.gitignore` | Keeps `.promptfoo/`, `__pycache__/`, `results.json`, and `.venv/` out of Git |

## What you need

Start Ollama from [01-lab-setup](../01-lab-setup/README.md) first, and verify `docker` and `act` are available:

- Docker running (`docker info` succeeds)
- `act` installed (`act --version`)
- Ollama running on port `11434` with `llama3.2:1b` pulled
- Python 3.10+ and `promptfoo` `0.127.0` (if you also want to run steps outside `act`)

## Ports

This lab opens no listening ports of its own. Containers launched by `act` reach your host Ollama service on `127.0.0.1:11434` (via `host.docker.internal` on macOS/Windows, or host networking on Linux). If you launch `promptfoo view` manually, it listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and stop it with `Ctrl+C` when done:

- **Port 11434 (`127.0.0.1:11434` on host, `http://host.docker.internal:11434` from container):** Ollama API server serving `llama3.2:1b`.
- **Port 15500 (`*:15500`, optional):** `promptfoo view --port 15500` if you run `promptfoo eval` directly on your laptop and inspect results in a browser (open `http://127.0.0.1:15500`).

## Start and check

1. Keep Ollama bound to `127.0.0.1:11434` (as configured in `01-lab-setup`). Check from your laptop that Ollama responds and `llama3.2:1b` is present:

```sh
curl -fsS http://127.0.0.1:11434/api/version
ollama list
```

2. From inside `course-labs/llmops-evals-observability-and-cost/06-ci-gate`, simulate a bad pull request that breaks prompt quality without breaking Python unit tests (if permission is denied, run `chmod +x worse-prompt.sh restore-prompt.sh` first). On Linux, `act` defaults to host networking, so pass `--env OLLAMA_BASE_URL=http://127.0.0.1:11434` to reach Ollama without widening its bind off `127.0.0.1`:

```sh
./worse-prompt.sh
act pull_request          # on Linux: act pull_request --env OLLAMA_BASE_URL=http://127.0.0.1:11434
```

Wait for the `catthehacker/ubuntu:act-24.04` image to pull on the first run and for the 5 eval cases to complete. You should see:

- `unit-tests` pass (`Ran 4 tests ... OK`) even with the bad prompt.
- `eval-gate` run `promptfoo eval`, print `=== LLM Eval Quality Gate ===` with a pass rate below `80.0%` (typically `0/5 (0.0%)`), list each failing test case with its `Reason:` and `Output:`, and end with `GATE FAILED` so the `act` workflow exits non-zero.

3. Restore the good prompt and re-run `act pull_request` to verify the green path:

```sh
./restore-prompt.sh
act pull_request          # on Linux: act pull_request --env OLLAMA_BASE_URL=http://127.0.0.1:11434
```

You should see `Pass rate: 5/5 (100.0%) | Threshold: 80.0% | Gate: PASS` and `GATE PASSED`, with the workflow succeeding (exit code `0`).

## Stop and clean up

Restore the good prompt and remove generated `results.json` when finished:

```sh
./restore-prompt.sh
rm -f results.json
```

If you temporarily widened `OLLAMA_HOST` on Linux for a bridged container setup, revert the `systemd` override (`sudo systemctl revert ollama && sudo systemctl restart ollama`) and remove the temporary firewall rule so port `11434` returns to `127.0.0.1` only.

## If it goes wrong

- **`Could not reach Ollama at http://host.docker.internal:11434`:** confirm Ollama is running on your laptop. On Linux, `act` defaults to host networking, so pass `act pull_request --env OLLAMA_BASE_URL=http://127.0.0.1:11434` instead of exposing Ollama on `0.0.0.0`. Only if you run `act` on an isolated bridge network (such as `--network bridge`), configure `Environment="OLLAMA_HOST=0.0.0.0:11434"` via `sudo systemctl edit ollama` and `sudo systemctl restart ollama` (never a second `ollama serve`, which fails with `address already in use`), block port `11434` from other machines in your host firewall allowing only the Docker bridge subnet (for example `172.17.0.0/16`) because `0.0.0.0` exposes Ollama's unauthenticated API to the network, and revert both when finished.
- **`Cannot connect to the Docker daemon`:** start Docker Desktop or the Docker service so `act` can launch runner containers.
- **`act` asks you to choose a default image:** confirm you ran `act pull_request` inside `06-ci-gate` where `.actrc` sits, or pass `-P ubuntu-24.04=catthehacker/ubuntu:act-24.04`.
- **On Apple Silicon Macs, an action complains about CPU architecture:** pass `--container-architecture linux/amd64` if an upstream action binary lacks an `arm64` build.
