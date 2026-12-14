# 01-lab-setup: Ollama, promptfoo and Langfuse

Lesson: [LLMOps Lab Setup: Ollama, promptfoo and Langfuse](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/llmops-lab-setup-ollama-promptfoo.html)

One script sets up the local LLMOps test kitchen on your laptop: Ollama serving two small open models (`llama3.2:1b` and `qwen2.5:1.5b`), `promptfoo` pointed at both models, and a self-hosted Langfuse stack in Docker Compose. No cloud account or paid key is needed.

| File | What it is |
| --- | --- |
| `setup.sh` | Checks tools, pulls both Ollama models, installs `promptfoo` `0.127.0`, starts Langfuse, and runs `check.sh`. Safe to re-run |
| `check.sh` | Read-only check of tool versions, Ollama models, a promptfoo smoke eval, and Langfuse health and login page |
| `reset.sh` | Runs `docker compose down -v`, runs `promptfoo cache clear`, keeps the downloaded Ollama models, and re-runs `setup.sh` |
| `docker-compose.yml` | Self-hosted Langfuse `4.97.0` (`langfuse-web`, `langfuse-worker`, Postgres 17, ClickHouse 26.8, Redis 7.4, MinIO) |
| `.env.example` | Dummy local settings and bootstrap login (`lab@example.com` / `labpassword`, keys `pk-lf-lab-public-key` / `sk-lf-lab-secret-key`) |
| `promptfooconfig.yaml` | Smoke-test config pointing promptfoo at `llama3.2:1b` and `qwen2.5:1.5b` on `127.0.0.1:11434` |
| `.gitignore` | Keeps `.env` and any local `.promptfoo/` folder out of Git |

## What you need

Install the tools in [../README.md](../README.md#what-you-need), with Docker running and at least 6 GB of memory allocated to Docker (16 GB laptop RAM recommended). Promptfoo `0.127.0` expects Node.js 22.22.2+, 24.15.0+, or 26+. The first run downloads about 2.3 GB for the two models plus container images for Langfuse.

On Windows, run commands inside WSL 2 and enable Docker Desktop's WSL integration for your distro (Settings > Resources > WSL Integration). Because WSL 2 uses NAT networking by default, either install Ollama inside WSL (`curl -fsSL https://ollama.com/install.sh | sh`) or enable mirrored networking in `%USERPROFILE%\.wslconfig`.

## Ports

Ollama and Langfuse bind `127.0.0.1` only, so they are not reachable from your local network. `promptfoo view` listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and press `Ctrl+C` when done:

- **Port 11434 (`127.0.0.1:11434`):** Ollama API server (default Ollama port).
- **Port 3000 (`127.0.0.1:3000`):** Langfuse web UI (`http://127.0.0.1:3000/auth/sign-in`) and ingestion API (`/api/public/health`).
- **Port 15500 (`*:15500` on demand):** promptfoo's local web viewer when you run `promptfoo view` (open `http://127.0.0.1:15500`).

Postgres, Redis, ClickHouse, and MinIO stay on the internal Docker Compose network and open no host ports.

## Start

Start Ollama first (open the Ollama app, or run `ollama serve` in another terminal), and make sure Docker is running. Then run:

```sh
./setup.sh
```

If you see `permission denied`, make the scripts executable once (`chmod +x setup.sh check.sh reset.sh`) or run `bash setup.sh`. Re-running `./setup.sh` is safe: it reuses pulled models, an existing `.env`, and running containers.

When `./setup.sh` succeeds, you should see:

- Both models pulled (`llama3.2:1b` and `qwen2.5:1.5b`) and listed by `ollama list`.
- `promptfoo --version` printed (such as `0.127.0`) and both providers passing the smoke eval.
- Langfuse running (`langfuse-web` and `langfuse-worker` up) and `All checks passed: both models pulled, promptfoo verified, and Langfuse reachable on http://127.0.0.1:3000.` at the end.

Open `http://127.0.0.1:3000/auth/sign-in` in your browser. You should see the Langfuse sign-in page; log in with the dummy bootstrap credentials from `.env.example` (`lab@example.com` and `labpassword`) to see the `Runbook Bot Lab` project.

## Check

Run the read-only checks any time (for example, after a laptop reboot):

```sh
./check.sh
```

You should see the versions of Docker, Compose, Node.js, Ollama, and `promptfoo --version`, both models in `ollama list`, a passing promptfoo table ending with `Successes: 2`, `Failures: 0`, `Errors: 0`, `Pass Rate: 100.00%`, `docker compose ps` showing running containers, `{"status":"OK",...}` from `/api/public/health`, and `login page: HTTP 200`.

## Reset and stop

To wipe Langfuse data (traces, projects, and databases) and clear promptfoo's response cache in `~/.promptfoo/cache` while keeping your downloaded Ollama models:

```sh
./reset.sh
```

Between study sessions, stop Langfuse without deleting its volumes (`docker compose down`) and bring it back later with `docker compose up -d`. To remove all containers and volumes completely, run `docker compose down -v`; to remove the models too, run `ollama rm llama3.2:1b qwen2.5:1.5b`.

## If it goes wrong

- **`FAILED: Ollama is not answering on 127.0.0.1:11434`:** open the Ollama app or run `ollama serve`, verify with `curl http://127.0.0.1:11434/api/version`, and re-run `./setup.sh`. On Windows WSL 2, `127.0.0.1` inside WSL uses NAT networking by default and cannot reach a Windows Ollama server: either install Ollama inside your WSL distro (`curl -fsSL https://ollama.com/install.sh | sh`) or add `networkingMode=mirrored` under `[wsl2]` in `%USERPROFILE%\.wslconfig` and run `wsl --shutdown`.
- **Langfuse times out waiting for `/api/public/health`:** first startup runs Postgres and ClickHouse migrations. Give Docker at least 6 GB of RAM, inspect `docker compose logs langfuse-web` and `docker compose logs clickhouse`, then re-run `./setup.sh`.
- **`npm install -g promptfoo@0.127.0` fails with `EACCES` or Node version errors:** use Node.js 22 LTS or newer, or configure npm's user prefix instead of running `sudo`.
