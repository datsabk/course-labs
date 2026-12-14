# LLMOps: Evals, Observability and Cost: labs

These are the hands-on labs for the free course
[LLMOps: Evals, Observability and Cost](https://abhishekkothari.in/free-courses/llmops-evals-observability-and-cost/index.html).
You run a small LLM app, a runbook bot, against two small open models on your own laptop and treat it like
production software: you score its answers with a promptfoo eval suite, compare prompts and models side by side,
check its retrieval and faithfulness, trace every call in a self-hosted Langfuse, track and cut its cost and
latency, and finish with a CI quality gate that fails a pull request when the eval scores drop. Each folder belongs
to one or more lessons, and the lesson tells you which folder to open and what to try.

Everything runs locally from open-source tools and open models. You do not need a cloud account, an API key or a
paid service, and the prices you see in the cost labs are illustrative numbers for local models, so nothing you do
here costs money.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | Runs Langfuse and its databases, and the CI job under `act` | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 (the `docker compose` plugin) | Starts the self-hosted Langfuse from its `docker-compose.yml` | `docker compose version` (expect v2.x) |
| Ollama | Serves the two small open models the labs compare | `ollama --version`, and `curl http://127.0.0.1:11434/api/version` once it runs |
| Node.js 22 LTS or newer (`22.22.2+`, `24.15.0+`, or `26+`), with npm | Runs promptfoo, the eval tool | `node --version` and `npm --version` |
| promptfoo | Runs the eval suites (`01-lab-setup` installs it) | `promptfoo --version` |
| Python 3.10 or newer, with `venv` and `pip` | The lab app and its Langfuse tracing are small Python programs | `python3 --version` and `python3 -m venv --help` |
| act | Runs the GitHub Actions quality gate on your laptop | `act --version` |
| curl | To check that each service answers | `curl --version` |
| A web browser | For the Langfuse UI and `promptfoo view` | open the local address the lab's README names |

On Windows, run everything inside WSL 2, enable Docker Desktop's WSL integration for your distro (Settings > Resources > WSL Integration), and either install Ollama inside WSL (`curl -fsSL https://ollama.com/install.sh | sh`) or set `networkingMode=mirrored` under `[wsl2]` in `%USERPROFILE%\.wslconfig` and run `wsl --shutdown` so `127.0.0.1:11434` is reachable from WSL. On Debian or Ubuntu, `python3 -m venv` needs the `python3-venv` package.

- **Memory:** Langfuse runs several containers (its web app, a worker and its databases) and each model needs a
  little memory while it answers. A machine with 16 GB of RAM is comfortable; give Docker at least 6 GB.
- **Disk:** keep about 10 GB free for the models, the container images and the Python and Node packages.
- **Speed:** small models on a laptop CPU take a few seconds per answer, and an eval suite sends many requests, so a
  full run takes a minute or more. That is normal, and the labs keep the suites small.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/llmops-evals-observability-and-cost
ls
```

You should see the numbered lab folders below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/llmops-evals-observability-and-cost

## The lab folders

Each lab builds on the earlier ones: `01-lab-setup` starts the models and Langfuse that every later lab uses, and the
capstone runs the whole pipeline in order.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-lab-setup/` | Ollama with two small models, promptfoo installed and pointed at them, a self-hosted Langfuse in Docker Compose, a check that each piece answers, and a reset | 7. LLMOps Lab Setup: Ollama, promptfoo and Langfuse |
| `02-promptfoo/` | A promptfoo config with prompts, providers and tests; assertions (contains, regex, JSON and a model-graded rubric); then two prompts against two models in one grid with pass rates, latency and tokens | 8. Your First Eval Suite with promptfoo, Step by Step; 9. Compare Prompts and Models Side by Side with promptfoo |
| `03-rag-evals/` | A RAG suite for the lab's small runbook bot with separate retrieval, faithfulness and answer relevance checks | 10. RAG Evals with promptfoo: Retrieval and Faithfulness |
| `04-langfuse/` | The lab app traced with the Langfuse SDK (retrieval span, generation, tokens and timings), traces tagged by feature, user and environment with model prices and budgets, and online eval scores on recent traces | 11. Trace LLM Calls with Langfuse: Prompts, Tokens, Latency; 12. LLM Cost Tracking and Budgets per Feature and User; 15. Monitor LLM Quality in Production with Online Evals |
| `05-optimise/` | Response caching, shorter prompts and capped output, routing easy requests to the smaller model, and a comparison of latency, tokens and eval pass rate for each | 13. Cut LLM Latency and Cost: Caching and Smaller Models |
| `06-ci-gate/` | A GitHub Actions workflow that runs the eval suite on every pull request, fails below a pass-rate threshold and reports the failing cases, run locally with `act` | 14. An LLM Eval Quality Gate in CI That Fails Bad PRs |
| `07-capstone/` | The whole pipeline in order: change the prompt, run the evals, let the CI gate decide, trace the new version, compare quality, latency and cost, and add a new case to the dataset | 16. Capstone: An LLMOps Pipeline from Prompt to Production |

## How the labs work

Every lab folder has its own `README.md`. It says how to start the lab, what you should see when it works, and how
to stop it and clean up. `cd` into the folder the lesson names and follow that README:

```sh
cd course-labs/llmops-evals-observability-and-cost/01-lab-setup   # the folder the lesson names
cat README.md                                                    # how to start, what to expect, how to clean up
```

For a lab that runs services with Docker Compose, such as Langfuse, the commands are:

```sh
docker compose up -d      # start the services in the background
docker compose ps         # every service should be running (or healthy)
docker compose down       # stop them; the data stays in the volumes
docker compose down -v    # stop them and delete the volumes, for a clean start
```

The Python labs use a virtual environment in the lab folder:

```sh
python3 -m venv .venv              # a virtual environment in the lab folder
. .venv/bin/activate               # same as `source .venv/bin/activate`; type `deactivate` to leave it
pip install -r requirements.txt    # each lab lists its own packages
```

Some things to know:

- **Localhost ports and network warnings.** Ollama (`127.0.0.1:11434`) and Langfuse in Docker Compose (`127.0.0.1:3000`) bind to localhost only, so they are reachable only from your own machine (Langfuse's Postgres, Redis, ClickHouse, and MinIO containers stay on the internal Docker network with no host ports). Two steps can open a port beyond localhost: `promptfoo view` (port `15500`) listens on all interfaces (`*:15500`) by default, so run it only on a trusted network and stop it with `Ctrl+C` when done; and on Linux, keep Ollama on `127.0.0.1:11434` when running `act` (`--env OLLAMA_BASE_URL=http://127.0.0.1:11434`), or if you temporarily bind `OLLAMA_HOST=0.0.0.0:11434` for a bridged container in `06-ci-gate` or `07-capstone`, firewall port `11434` to the Docker bridge and revert it afterwards.
- **Dummy passwords only.** Every password, key and token in the labs (for example the Langfuse login and its
  project keys) is a dummy value made up for the lab. Never reuse it for anything real, and never put a real key in
  a lab file.
- **`down -v` deletes your traces.** The `-v` flag removes the volumes that hold Langfuse's data, so the next start
  is empty. Use plain `docker compose down` between sessions, and `down -v` when you are done or want a clean start.
- **Answers vary.** A model does not give the same words every time, so your scores and outputs will not match the
  lesson's exactly. The lab READMEs say what to look for, and the evals are built to tolerate that.
