# 16-capstone: package and run the handbook assistant with Docker

Lesson: [Capstone: Package and Run Your LLM App with Docker](https://abhishekkothari.in/courses/building-llm-apps/package-your-llm-app-with-docker.html)

The web UI of `15-web-ui`, packed like a food truck: the app and its model server start together with one Compose
command, and everything they need is inside. `docker-compose.yml` runs two services on one network, `ollama` (the
model server) and `app` (FastAPI and uvicorn, built from the `Dockerfile` here). The app finds Ollama by its service
name, at `http://ollama:11434`. Two named volumes keep what is slow to make: the downloaded models and the index.

| File | What it is |
| --- | --- |
| `docker-compose.yml` | The two services, the published port, the environment, the two volumes, the health checks and the start order |
| `Dockerfile` | The app image: `python:3.13.18-slim`, a non-root user, the packages, the code, and `uvicorn` as the start command |
| `.dockerignore` | What never goes into the image: a local `.venv`, Python caches, a local `index.json`, `.env` |
| `app.py` | The web service of `15-web-ui`, plus `GET /health` for the health check |
| `rag.py` | As in `15-web-ui`, with `CHAT_MODEL` readable from the environment and hints that fit this folder |
| `index.py` | The index step of `15-web-ui`; it saves to `INDEX_PATH` (`/data/index.json`) when that is set |
| `citations.py`, `static/index.html` | Copied from `15-web-ui` (only comments and one message changed) |
| `data/handbook/` | The six handbook files of the earlier labs, built into the image |
| `requirements.txt` | The same pins as `15-web-ui`: `requests`, `pydantic`, `fastapi`, `uvicorn` |

**Ports:** the app is published on port 8000 at `http://localhost:8000`, on 127.0.0.1 only, so only your own machine
can reach it. Ollama listens on port 11434 inside the Compose network and is not published at all: only the app
needs it. Inside the app container, `localhost` means the app container itself.

**You need:** Docker with Compose v2, about 6 GB of memory for Docker and about 3 GB of free disk. This project has
its own model volume, so the models download again (about 2 GB for `llama3.2:3b` and about 300 MB for
`nomic-embed-text`), plus a few hundred MB for the app image. Python on your laptop is not needed: it runs in the
image.

**Before you start:** stop the other labs so they do not hold port 8000 or a second copy of a model in memory.
Press Ctrl+C where the `15-web-ui` uvicorn runs, and run `docker compose down` in `01-ollama-setup`.

## Start it: three steps

```sh
cd course-labs/building-llm-apps/16-capstone
docker compose up --build -d
docker compose exec ollama ollama pull llama3.2:3b
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec app python index.py
```

1. **Start.** `up --build -d` builds the app image, downloads `ollama/ollama:0.40.19` the first time, creates the
   network and the two volumes, starts `ollama`, waits until its health check passes, then starts `app`. You should
   see lines like these at the end (trimmed; the wording varies by Compose version):

   ```text
    ✔ Network 16-capstone_default         Created
    ✔ Volume "16-capstone_ollama-models"  Created
    ✔ Volume "16-capstone_index-data"     Created
    ✔ Container 16-capstone-ollama-1      Healthy
    ✔ Container 16-capstone-app-1         Started
   ```

2. **Pull the models, once.** Each pull prints `pulling manifest`, progress bars and `success`. They are saved in
   the volume `16-capstone_ollama-models`, so you never pull them again unless you delete it.
3. **Index the documents, once.** `index.py` runs inside the app container and talks to Ollama over the network.
   You should see (the time varies):

   ```text
   Loaded 6 files from data/handbook and cut 34 chunks (--mode headings --size 800 --overlap 100)
   Embedded 34 chunks with nomic-embed-text in 6.2 s, 768 numbers each
   Saved the chunks and their vectors to /data/index.json
   ```

## Check it

```sh
docker compose ps
curl http://localhost:8000/health
```

`docker compose ps` should list both containers as `Up` and `(healthy)`; only `16-capstone-app-1` shows
`127.0.0.1:8000->8000/tcp` under PORTS, while Ollama shows only `11434/tcp`, which is not published. Right after a
start the app can show `(health: starting)` for a few seconds. The health endpoint should print
`{"status":"ok","index_ready":true}`; `false` means the index step has not run yet.

Open http://localhost:8000 and ask `How many days of sick leave do I get?`. You should see the answer appear a few
words at a time, for example `You get 8 days of paid sick leave per year [1].`, then `Done.` and a Sources list such
as `[1] 03-leave.md, "Sick leave"`. The first question after a start is slower while Ollama loads both models into
memory. Wording, ranks and numbers vary. `Who won the 2011 cricket World Cup?` should give `Not found in the documents.`

Now prove that the volumes work:

```sh
docker compose down
docker compose up -d
```

`down` removes both containers and the network, but not the volumes. After `up -d`, ask again: it answers without
another pull or index step. `docker compose exec ollama ollama list` still shows both models.

Logs: `docker compose logs app` shows uvicorn's lines, one per request, and the reason for any error;
`docker compose logs -f` follows both services until Ctrl+C.

## Stop it and clean up

```sh
docker compose down                   # remove the containers and the network; keep the models and the index
docker compose down -v --rmi local    # also delete both volumes and the app image built here
```

`-v` deletes the two named volumes, so the next start needs the pulls and the index step again. `--rmi local`
removes the image Compose built for `app`, but not `ollama/ollama:0.40.19`, which `01-ollama-setup` uses too;
remove that one with `docker image rm ollama/ollama:0.40.19` when you have finished the course.

## Change it

- **Your code:** edit a `.py` file, then run `docker compose up --build -d`. Only the last image layer is rebuilt.
- **Other documents:** put your own `.md` or `.txt` files in `data/handbook/` (and remove the handbook files), run
  `docker compose up --build -d`, then `docker compose exec app python index.py` and `docker compose restart app`,
  because the app keeps the old index in memory until it restarts.
- **Another chat model:** pull it, for example `docker compose exec ollama ollama pull llama3.1:8b`, set
  `CHAT_MODEL` in `docker-compose.yml`, and run `docker compose up -d`. A bigger model needs more memory and answers
  more slowly on a CPU. Changing the embedding model also means a new index.

## Common errors

- **`port is already allocated`** or **`address already in use`** for 8000: the `15-web-ui` uvicorn, or another
  program, still holds port 8000. Stop it, or change the left-hand port, for example `"127.0.0.1:8001:8000"`.
- **`up` stops because the `ollama` container is unhealthy:** run `docker compose logs ollama`. The usual causes are
  too little memory or disk for Docker.
- **`service "app" is not running`** from `docker compose exec`: start the project first with `docker compose up -d`.
- **`Error: Ollama answered HTTP 404`** from `index.py`: `nomic-embed-text` is not pulled in this project yet.
  Run the pull command it prints.
- **`The document index is missing`** on the page: run `docker compose exec app python index.py`.
- **`The model server stopped part way through the answer`** right after the sources appear: often the chat model
  is not pulled. `docker compose logs app` shows the reason, such as `HTTP 404`.
- **`The assistant is not available right now`:** the app cannot reach Ollama. Check `docker compose ps`; the app
  log says `cannot connect to Ollama at http://ollama:11434` when the `ollama` service is stopped.
- **`Error: cannot write /data/index.json: Permission denied`:** the `index-data` volume was made by something else
  before this image. Delete it with `docker compose down -v` (this also deletes the models) and start again.
