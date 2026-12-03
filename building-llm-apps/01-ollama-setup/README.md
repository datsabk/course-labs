# 01-ollama-setup: run an LLM locally with Ollama

Lesson: [Run an LLM Locally with Ollama, Step by Step](https://abhishekkothari.in/courses/building-llm-apps/run-an-llm-locally-with-ollama.html)

This lab starts the Ollama model server in Docker, downloads the small open model `llama3.2:3b` (about 2 GB) and
sends it a first prompt. Every later lab in the course calls this server, so keep it running while you work.

| File | What it is |
| --- | --- |
| `docker-compose.yml` | One service, `ollama`, from the pinned image `ollama/ollama:0.40.19`, with port 11434 published on 127.0.0.1 and a named volume, `ollama-models`, mounted at `/root/.ollama` |

**Port:** the lab uses port 11434 on your machine (127.0.0.1 only), the Ollama API. Nothing else needs to listen on
that port: quit the Ollama desktop app if you installed it, or stop its service on Linux
(`sudo systemctl stop ollama`).

**Memory and disk:** about 4 GB of free memory while the model answers, and about 2 GB of disk for the model.
Check what Docker may use with `docker info | grep "Total Memory"`; on Docker Desktop raise it under
Settings > Resources.

## Start it

Run these in this folder:

```sh
docker compose up -d                                  # start Ollama in the background
docker compose ps                                     # check that it runs
curl http://localhost:11434/api/version               # ask the server for its version
docker compose exec ollama ollama pull llama3.2:3b    # download the model once
```

You should see:

- `docker compose ps` lists `01-ollama-setup-ollama-1` with a STATUS of `Up …` and PORTS
  `127.0.0.1:11434->11434/tcp`.
- `curl` prints `{"version":"0.40.19"}`.
- `ollama pull` prints `pulling manifest`, one progress bar per file of the model (the largest is about 2.0 GB),
  then `verifying sha256 digest`, `writing manifest` and `success`.

The first `up` also downloads the Ollama image, so it takes a minute or two.

## First prompt, two ways

1. Chat in the terminal (type `/bye` or press Ctrl+D to leave):

   ```sh
   docker compose exec ollama ollama run llama3.2:3b
   ```

   You should see the prompt `>>> Send a message (/? for help)`. Type a question and the answer appears word by word.

2. Call the HTTP API with curl:

   ```sh
   curl localhost:11434/api/generate -d '{"model":"llama3.2:3b","prompt":"Say hello in five words","stream":false}'
   ```

   You should see one line of JSON. Its `response` field holds a short greeting (the words change from run to run),
   `done` is `true`, and timing fields such as `total_duration` (in nanoseconds) and `eval_count` (tokens written)
   follow. The first call after a start is slower because the model loads into memory.

Docker on a Mac has no GPU access, so the model runs on the CPU. `docker compose exec ollama ollama ps` shows
`100% CPU` in the PROCESSOR column while the model is loaded. A few seconds per short reply is normal.

## Housekeeping

```sh
docker compose exec ollama ollama list     # models you have downloaded: NAME, ID, SIZE, MODIFIED
docker compose stop                        # stop the container, keep it
docker compose start                       # start it again
docker compose down                        # remove the container; the models stay in the volume
docker compose down -v                     # remove the container AND the volume with the models
```

The models live in the container at `/root/.ollama/models` (folders `blobs` and `manifests`), which is the named
volume `01-ollama-setup_ollama-models` on your machine. `docker volume ls` lists it.

## Stop it

`docker compose down` when you finish for the day. Use `docker compose down -v` only when you are done with the
course, because the next start must download the models again.

## Common errors

- **Port already in use:** `up` fails with an error that ends in `address already in use` or
  `port is already allocated`. Something else holds port 11434, usually an Ollama desktop app or service. Quit it
  (macOS menu bar, or `sudo systemctl stop ollama` on Linux), or find it with `lsof -i :11434`, then run
  `docker compose up -d` again.
- **Out of memory:** the reply is an error such as `model requires more system memory (… GiB) than is available
  (… GiB)`, or one that says the model's runner process was killed (`signal: killed`). Give Docker more memory, close
  other heavy programs, or try the smaller `llama3.2:1b` (about 1.3 GB).
- **Model not found:** `{"error":"model 'llama3.2' not found"}`. The API only uses models you have pulled, and the
  name must match `ollama list` exactly, tag included. Pull it, or fix the name to `llama3.2:3b`.
