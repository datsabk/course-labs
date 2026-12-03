# 15-web-ui: a web UI for the handbook assistant

Lesson: [Add a Simple Web UI to Your LLM App, Hands-On](https://abhishekkothari.in/courses/building-llm-apps/web-ui-for-your-llm-app.html)

The RAG app of the earlier labs, behind a shop counter. `app.py` is a small FastAPI web service with two routes:
`GET /` serves one HTML page, and `POST /ask` retrieves the top 4 chunks of the handbook, then streams the answer
back while the model writes it, with the chunks it cites as a Sources list. The page shows the words as they arrive
and puts every piece of text from the server in with `textContent`, never `innerHTML`.

| File | What it is |
| --- | --- |
| `app.py` | The web service: `GET /`, `POST /ask`, the checks on the question, and the events of the stream |
| `static/index.html` | The page: a question box, an Ask button, a status line, the answer and the Sources list; its script reads the stream |
| `rag.py` | `embed()`, `retrieve()` and `label()` as before, `chat_stream()` (new) and `OLLAMA_URL`, which you can set in the environment |
| `citations.py` | The citation checks of `10-citations`, copied; `app.py` uses `cited_numbers()` and `check_citations()` |
| `index.py` | The index step of `14-observability`: the same 34 chunks of the handbook into `index.json` |
| `data/handbook/` | The six handbook files of the earlier labs |
| `requirements.txt` | `requests==2.34.2`, `pydantic==2.14.4`, `fastapi==0.165.0`, `uvicorn==0.55.0` |

**Ports:** the app listens on port 8000 at `http://localhost:8000`. Uvicorn binds to 127.0.0.1 unless you pass
`--host`, so only your own machine can reach it. The app calls the Ollama API on port 11434, which
`01-ollama-setup` publishes on 127.0.0.1 only.

**You need:** Python **3.11** or newer with `venv` (FastAPI 0.165.0 and uvicorn 0.55.0 no longer install on 3.10),
a web browser, and the Ollama container from `01-ollama-setup` running with `llama3.2:3b` and `nomic-embed-text`
pulled.

## Start it

```sh
python3 --version                  # 3.11 or newer
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 index.py data/handbook
uvicorn app:app --port 8000
```

You should see pip end with `Successfully installed`, then `Loaded 6 files from data/handbook and cut 34 chunks`
and `Saved the chunks and their vectors to index.json`, then uvicorn start and wait:

```text
INFO:     Started server process [41873]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

The process number differs. Leave this terminal open: uvicorn prints one line per request there, and the
details of any error. Run the commands below in a second terminal.

## Check it

### 1. The page

Open http://localhost:8000 and ask `How many days of sick leave do I get?`. You should see the status line say
`Searching the handbook...`, then four sources appear, then the answer appear a few words at a time, for example
`You get 8 days of paid sick leave per year [1].` When it ends, the status line says `Done.` and the Sources list
keeps only the cited chunks, such as `[1] 03-leave.md, "Sick leave"`. The first question after a start is slower,
because Ollama loads both models into memory first. Wording, ranks and numbers vary.

Ask `Who won the 2011 cricket World Cup?`. You should see `Not found in the documents.`, no sources, and
`The handbook does not answer this question.` The best chunk scores below 0.5, so the model is not called.

### 2. The stream, with curl

```sh
curl -N http://localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "How many days of sick leave do I get?"}'
```

`-N` tells curl to print each piece as it arrives instead of buffering. You should see one JSON object per line:
the sources first, then many `token` lines, then `done`. Trimmed; the scores, ranks and words are illustrative:

```text
{"type": "sources", "sources": [{"number": 1, "label": "03-leave.md, \"Sick leave\"", "score": 0.731}, ...]}
{"type": "token", "text": "You"}
{"type": "token", "text": " get"}
...
{"type": "done", "status": "answered", "cited": [1], "problems": []}
```

Add `"stream": false` to the JSON and you get one object instead, with `answer`, `sources` (only the cited
ones), `status` and `problems`.

### 3. The errors, on purpose

```sh
curl -i http://localhost:8000/ask -H 'Content-Type: application/json' -d '{"question": "   "}'
python3 -c 'import json; print(json.dumps({"question": "tea " * 300}))' |
  curl -s http://localhost:8000/ask -H 'Content-Type: application/json' -d @-
```

You should see `HTTP/1.1 400 Bad Request` and `{"detail":"Please type a question first."}` for the first, and
`Your question is 1,199 characters long. Please keep it to 1,000 or fewer.` for the second. The page shows the
same messages in red when you click Ask with an empty box or paste in a very long text.

Now stop Ollama: run `docker compose stop` in `01-ollama-setup` and ask again on the page. You should see
`The assistant is not available right now: the model server is not answering. Please try again in a minute.`
The uvicorn terminal shows the reason, `WARNING:  POST /ask: cannot connect to Ollama at http://localhost:11434`,
and the request line ends in `503 Service Unavailable`. Run `docker compose start` there and ask again: it works.

Stop uvicorn with Ctrl+C and click Ask: the page says `Cannot reach the app. Is uvicorn still running?`

## The limits of this demo

There is no login and no rate limit: anyone who can reach port 8000 can ask as many questions as they like, and
each one keeps your CPU busy for seconds. That is fine on 127.0.0.1. Do not start it with `--host 0.0.0.0`, which
would make it reachable from your network, until you have added both. It also leaves out the input scan of
`13-guardrails` to stay short.

## Stop it

Press Ctrl+C in the uvicorn terminal. You should see `Shutting down` and `Finished server process`. Type
`deactivate` to leave the virtual environment, and run `docker compose stop` in `01-ollama-setup` when you finish.
`index.json` can be rebuilt with `python3 index.py data/handbook`; restart uvicorn after you rebuild it.

## Common errors

- **`ERROR: Could not find a version that satisfies the requirement fastapi==0.165.0`** from pip: your Python is
  older than 3.11. Install a newer one and make the virtual environment with it, for example `python3.12 -m venv .venv`.
- **`address already in use`** from uvicorn: something else listens on port 8000, perhaps another uvicorn. Stop it,
  or use `--port 8001` and open http://localhost:8001.
- **`Error loading ASGI app. Could not import module "app"`:** run uvicorn in this folder, `15-web-ui`.
- **`The document index is missing`** on the page: run `python3 index.py data/handbook`, then restart uvicorn.
- **`The assistant is not available right now`** on the page: Ollama is not answering on port 11434. Start it in
  `01-ollama-setup` with `docker compose up -d`; the uvicorn terminal shows the exact reason, such as a model that
  is not pulled (`HTTP 404`).
- **`Check this answer against the handbook: its citations did not check out`:** the model cited no chunk, or a
  number that does not exist. Ask again or rephrase; a 3B model does not always follow the citation rule.
