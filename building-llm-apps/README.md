# Building LLM Apps: labs

These are the hands-on labs for the free course
[Building LLM Apps](https://abhishekkothari.in/courses/building-llm-apps/index.html).
You run an open LLM on your own laptop with Ollama in Docker, then build small Python apps around it: a first API
call, a chat with history, structured JSON, tool calling and an agent loop, a RAG app over a sample company handbook
with checked citations, evals, latency measurements, guardrails and logging, and finally a web UI that you package
with Docker Compose. Each folder belongs to one lesson, and the lesson tells you which folder to open and what to try.

Everything runs locally from public open-source images and open models. You do not need a cloud account, an API key
or any paid service.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | Runs the Ollama model server and, in the capstone, your app | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 (the `docker compose` plugin) | Starts Ollama and the capstone from their `docker-compose.yml` | `docker compose version` (expect v2.x) |
| Python 3.10 or newer, with `venv` and `pip` (3.11 or newer for `15-web-ui`, whose FastAPI and uvicorn need it) | The labs from `02-python-first-request` on are small Python programs | `python3 --version` and `python3 -m venv --help` |
| curl | To call the Ollama API by hand | `curl --version` |
| A web browser | For the web UI in `15-web-ui` and `16-capstone` | open http://localhost:8000 once that lab runs |

On Windows, run everything inside WSL 2. On Debian or Ubuntu, `python3 -m venv` needs the `python3-venv` package.

- **Memory:** the main model, `llama3.2:3b`, needs about 4 GB of free memory while it answers. Give Docker at least
  6 GB (8 GB is more comfortable). Check with `docker info --format '{{.MemTotal}}'` (in bytes); on Docker Desktop
  change it under Settings > Resources.
- **Disk:** about 7 GB free: roughly 2 GB for `llama3.2:3b`, about 1.9 GB for `qwen2.5:3b` (the agent lab,
  `06-agent-loop`, uses it), about 300 MB for the `nomic-embed-text` embedding model, and the rest for images and
  Python packages.
- **Speed:** Docker on a Mac has no GPU access, so the model runs on the CPU. A reply takes a few seconds, and the
  first request after a pause is slower while the model loads. That is normal.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/building-llm-apps
ls
```

You should see the numbered lab folders below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/building-llm-apps

## The lab folders

Each lab builds on the earlier ones: the RAG labs reuse the chunking and embedding code, and the last two wrap the
RAG app in a web UI and a container.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-ollama-setup/` | Ollama in Docker Compose on port 11434 with a volume for models, `llama3.2:3b` pulled, a first prompt with `ollama run` and `curl` | 1. Run an LLM Locally with Ollama, Step by Step |
| `02-python-first-request/` | A virtual environment and a first `/api/chat` call with `requests`: token counts, streaming, timeouts, errors, the OpenAI-compatible endpoint | 2. Call an LLM API from Python: Your First Request |
| `03-chat-history/` | A terminal chat loop that resends the history, a system prompt, and trimming to the last few turns | 3. Chat History and System Prompts, Hands-On |
| `04-structured-json/` | Name, date and priority from a support email with `format: "json"` and a JSON schema, validated with one retry | 4. Get Structured JSON Output from an LLM, Hands-On |
| `05-tool-calling/` | A `get_weather(city)` tool with fake data: describe it, read `tool_calls`, run it, send the result back | 5. LLM Tool Calling Explained with a Working Example |
| `06-agent-loop/` | An agent loop with read-only `list_files` and `read_file` tools, a step limit, an allow-list and a step log | 6. Build a Simple AI Agent Loop in Python |
| `07-chunking/` | A fictional company handbook in Markdown split into chunks, by size with overlap and by headings, each with its source file and position (standard library only, no model) | 7. Chunking Documents for RAG: A Practical Guide |
| `08-embeddings/` | `nomic-embed-text` embeddings from `/api/embed`, cosine similarity, and every chunk embedded to a file | 8. Create Embeddings Locally with Ollama, Hands-On |
| `09-rag-app/` | The RAG app: an index step, top-k retrieval, and a prompt that answers only from the retrieved chunks | 9. Build a RAG App over Your Own Documents |
| `10-citations/` | Numbered chunks, an `answer` and `sources` result, citation checks in code, and a "not found" threshold | 10. Make Your RAG App Cite Its Sources, Hands-On |
| `11-evals/` | A 20-question JSONL test set, retrieval hit rate, answer checks, an optional local judge, saved runs | 11. Evaluate Your LLM App with a Small Test Set |
| `12-latency-cost/` | Ollama's timing fields, tokens per second, time to first token, `keep_alive`, and a cost estimate | 12. LLM Latency and Cost: Measure and Reduce Both |
| `13-guardrails/` | A poisoned document that tries prompt injection, delimited untrusted text, and output checks | 13. LLM Guardrails: Prompt Injection and Safe Outputs |
| `14-observability/` | A JSON log line per request, timed `retrieve` and `generate` spans, token counts per day, optional OpenTelemetry and Jaeger | 14. Observe Your LLM App: Logs, Traces and Token Usage |
| `15-web-ui/` | A FastAPI `POST /ask` endpoint that streams the answer, and a plain HTML page with a sources list | 15. Add a Simple Web UI to Your LLM App, Hands-On |
| `16-capstone/` | A Dockerfile and a Compose file with `ollama` and `app` services, volumes, health checks and a model pull | 16. Capstone: Package and Run Your LLM App with Docker |

## How the labs work

Every lab folder has its own `README.md`. It says how to start the lab, what you should see when it works, and how
to stop it and clean up. There are two kinds of lab.

**The Ollama server (Docker Compose).** `01-ollama-setup` starts the model server that the Python labs call on
http://localhost:11434:

```sh
cd 01-ollama-setup                                  # the folder the lesson names
docker compose up -d                                # start Ollama in the background
docker compose ps                                   # the service should be running
docker compose exec ollama ollama pull llama3.2:3b  # download the model once (about 2 GB)
docker compose down                                 # stop it; the models stay in the volume
docker compose down -v                              # stop it and delete the volume with the models
```

**The Python labs.** Keep Ollama running. In the lab folder, make a virtual environment, activate it and install
the lab's packages:

```sh
cd course-labs/building-llm-apps/02-python-first-request
python3 -m venv .venv              # a virtual environment in the lab folder
. .venv/bin/activate               # same as `source .venv/bin/activate`; type `deactivate` to leave it
pip install -r requirements.txt    # each lab lists its own packages
```

An activated environment stays active when you `cd` to another lab folder, so you can reuse it: run
`pip install -r requirements.txt` in each new folder. Then run the script the lab's README names; it also says
what the script should print.

Some things to know:

- **`down -v` deletes the models.** The `-v` flag removes the volume that holds the downloaded models, so the next
  start downloads them again. Use plain `docker compose down` between sessions, and `down -v` when you are done.
- **One Ollama at a time.** The capstone starts its own `ollama` service, which only its app can reach, with its
  own model volume. Run `docker compose down` in `01-ollama-setup` first, so two servers do not each hold a model in
  memory, and stop the `15-web-ui` server (Ctrl+C) to free port 8000.
- **Localhost only.** Every published port listens on 127.0.0.1 only, so Ollama (11434), the optional Jaeger of
  `14-observability` (16686 and 4318) and the web UI (8000) are reachable from your own machine and not from your
  network.
- **No real secrets.** No lab needs an API key or a password. Any key, token or password in a lab (for example in
  the guardrails lab's redaction checks) is a dummy value made up for the exercise.
- **Answers vary.** A model does not give the same words every time, so your output will not match the lesson's
  exactly. The lab READMEs say what to look for.

## Troubleshooting

- **`connection refused` on port 11434:** Ollama is not running. Start it in `01-ollama-setup` and check it with
  `curl http://localhost:11434/api/version`.
- **`model 'llama3.2:3b' not found` (HTTP 404):** pull it with `docker compose exec ollama ollama pull llama3.2:3b` (and
  `nomic-embed-text` for the embedding labs). See what you have with `docker compose exec ollama ollama list`.
- **The container stops or a reply never comes:** Docker is short of memory. Raise its memory limit and close other
  heavy programs.
- **`ModuleNotFoundError` in Python:** activate the virtual environment and run `pip install -r requirements.txt`
  in the lab folder.
