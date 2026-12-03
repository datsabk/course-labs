# 02-python-first-request: call an LLM API from Python

Lesson: [Call an LLM API from Python: Your First Request](https://abhishekkothari.in/courses/building-llm-apps/call-an-llm-api-from-python.html)

Three small Python scripts that call the Ollama server from `01-ollama-setup` over HTTP with the `requests`
library: one complete reply with token counts, a streamed reply, and the same model through the OpenAI-compatible
endpoint. They also show what a good error message looks like when the server is down or the model is missing.

| File | What it is |
| --- | --- |
| `requirements.txt` | The only dependency, `requests==2.34.2` |
| `first_request.py` | `POST /api/chat` with `"stream": false`: prints the reply, then `prompt_eval_count` (tokens in), `eval_count` (tokens out), `done` and the total time. Catches a timeout, a refused connection and an HTTP error such as 404 for a missing model |
| `stream_request.py` | The same call streamed: prints the text as the chunks arrive (or each raw JSON line with `--raw`), then the chunk count and the token counts from the last chunk |
| `openai_compat.py` | Optional: `POST /v1/chat/completions` on the same server, the request shape many hosted APIs use, and prints `choices[0].message.content` |

**Port:** the scripts call the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv` (on Debian or Ubuntu, `sudo apt install python3-venv`), and the
Ollama container from `01-ollama-setup` running with `llama3.2:3b` pulled.

## Start it

First check that Ollama is up (in `01-ollama-setup`, `docker compose up -d` starts it):

```sh
curl http://localhost:11434/api/version     # prints a version, e.g. {"version":"0.40.19"}
```

Then, in this folder:

```sh
python3 -m venv .venv               # create a virtual environment in .venv
. .venv/bin/activate                # use it in this terminal; your prompt now starts with (.venv)
pip install -r requirements.txt     # install requests into .venv
python3 first_request.py            # send the first request
```

You should see:

- `pip` ends with a line that starts `Successfully installed` and includes `requests-2.34.2`.
- `first_request.py` prints the model's answer (a short explanation of an API; the words change from run to run),
  a blank line, then one line such as
  `prompt_eval_count=36 (tokens in), eval_count=58 (tokens out), done=True, 4.2 s in total`
  (illustrative numbers). The first run after a start is slower because the model loads into memory.

## Check it: streaming, errors and the OpenAI-compatible endpoint

```sh
python3 stream_request.py               # the poem appears a few characters at a time
python3 stream_request.py --raw         # every JSON line: "done":false ... then "done":true with the counts
python3 first_request.py --model llama3.2   # a model you never pulled
python3 first_request.py --timeout 0.5      # a read timeout far shorter than the model needs
python3 openai_compat.py                # same model, OpenAI-style request and reply
```

You should see:

- `stream_request.py` writes the reply word by word, then a line such as `61 chunks received. Last chunk: done=True,
  prompt_eval_count=36, eval_count=60` (illustrative numbers). With `--raw`, every line is a JSON object with `"done":false` and a few
  characters in `message.content`, and the last one has `"done":true`, an empty `content` and the counts.
- `--model llama3.2` prints `Error: Ollama answered HTTP 404: model 'llama3.2' not found` and a hint to check
  `ollama list` or pull the model. `llama3.2` means `llama3.2:latest`, which the course never pulls.
- `--timeout 0.5` prints `Error: no reply from Ollama within 0.5 seconds.` and a hint.
- `openai_compat.py` prints an answer, then a `usage:` line with `prompt_tokens` and `completion_tokens`.

Now stop Ollama and run the first script again:

```sh
cd ../01-ollama-setup && docker compose stop && cd ../02-python-first-request
python3 first_request.py
```

You should see `Error: cannot connect to Ollama at http://localhost:11434.` and the hint to start the container,
not a traceback. Start it again with `docker compose start` in `01-ollama-setup`.

## Stop it

The scripts exit on their own; there is nothing to stop in this folder. Type `deactivate` to leave the virtual
environment, and run `docker compose stop` (or `down`) in `01-ollama-setup` when you finish. Delete the `.venv`
folder if you want to start over: it only holds the installed packages.

## Common errors

- **`ensurepip is not available`** when you create the virtual environment: on Debian or Ubuntu, install the
  `python3-venv` package and run `python3 -m venv .venv` again.
- **`error: externally-managed-environment`** from `pip`: the virtual environment is not active, so pip refuses to
  change the system Python. Run `. .venv/bin/activate` first.
- **`ModuleNotFoundError: No module named 'requests'`:** same cause in a new terminal. Activate `.venv` again.
- **`cannot connect to Ollama`:** nothing answers on port 11434, usually because the container is stopped. Start it
  in `01-ollama-setup` and check with `curl http://localhost:11434/api/version`.
- **`HTTP 404: model '…' not found`:** the name must match `ollama list` exactly, tag included (`llama3.2:3b`).
