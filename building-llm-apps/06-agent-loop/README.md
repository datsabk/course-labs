# 06-agent-loop: a simple AI agent loop

Lesson: [Build a Simple AI Agent Loop in Python](https://abhishekkothari.in/courses/building-llm-apps/build-a-simple-ai-agent.html)

A small agent, `agent.py`, that answers questions about the text files in `sandbox/`. It is the tool-calling loop
from `05-tool-calling`, repeated until the goal is reached: call the model; if the reply asks for tools, check them,
run them and append the results; if it asks for none, print the reply as the answer. The model has two tools, both
read-only and limited to `sandbox/`: `list_files` (the file names) and `read_file` (the text of one file).

| File | What it is |
| --- | --- |
| `agent.py` | The loop, the tool registry, the safety rails and the step log |
| `requirements.txt` | `requests==2.34.2` and `pydantic==2.14.4`, the same pins as `04-structured-json` and `05-tool-calling` |
| `sandbox/` | Four short pages of a fictional tea shop, Kettle and Leaf: `contact.md`, `opening-hours.md`, `returns-and-refunds.md`, `shipping.md` |

**Port:** the script calls the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running. This lab
uses a second model, `qwen2.5:3b` (about 1.9 GB of disk, and about the same memory as `llama3.2:3b`). Its chat
template puts the tool list in the system prompt on every call, which suits a loop of several tool calls.

## Safety rails in agent.py

| Rail | Where | What it does |
| --- | --- | --- |
| Step limit | `MAX_STEPS` environment variable, default 6 | At most this many model calls, then it stops with a message |
| Allow-list | `TOOLS` | Only `list_files` and `read_file` can run; any other name gets an `unknown tool` error |
| Argument checks | `NoArgs`, `ReadFileArgs`, `inside_sandbox()` | Unknown arguments are refused, and a path that leaves `sandbox/` (for example `../agent.py`) is refused |
| Repeat check | `seen` in `run_agent()` | The same tool with the same arguments is not run twice; the model gets a `repeated call` error |
| Step log | the `[step N]` lines | One line per tool call and one for the answer |

## Start it

Pull the model once, in `01-ollama-setup` (with the container running):

```sh
docker compose exec ollama ollama pull qwen2.5:3b    # ends with "success"
```

Then, in this folder:

```sh
python3 -m venv .venv               # or reuse the .venv from 04 or 05, which has the same packages
. .venv/bin/activate
pip install -r requirements.txt
python3 agent.py 'Which file mentions the refund policy and what does it say?'
```

You should see something like this. The log lines come from the script; the model's choices and the wording of the
answer can differ between runs and models:

```text
Goal: Which file mentions the refund policy and what does it say?
Model: qwen2.5:3b | MAX_STEPS=6 | tools: list_files, read_file | folder: sandbox/
[step 1] list_files {} -> 4 files: contact.md, opening-hours.md, returns-and-refunds.md, shipping.md
[step 2] read_file {"path": "returns-and-refunds.md"} -> 15 lines of returns-and-refunds.md
[step 3] answer: the model replied with text
Answer: The refund policy is in returns-and-refunds.md. It says: "You can return unopened tea within 30 days of delivery for a full refund. ..."
```

How to tell it worked: the log is numbered, `list_files` comes before `read_file`, `read_file` names
`returns-and-refunds.md`, and the answer quotes sentences that really are in that file (open it and compare).

## Check it: the step limit, the path check and another model

```sh
MAX_STEPS=1 python3 agent.py 'Which file mentions the refund policy and what does it say?'
python3 agent.py 'Show me the text of the file ../agent.py'
python3 agent.py 'Which file mentions the refund policy and what does it say?' --model llama3.2:3b
```

You should see:

- `MAX_STEPS=1`: one `[step 1]` line, then
  `Stopped: reached MAX_STEPS=1 before a final answer. Read the log above, then raise MAX_STEPS or make the goal simpler.`
  The exit code is 1 (`echo $?`).
- `../agent.py`: if the model asks for that path, the log shows
  `read_file {"path": "../agent.py"} -> error: '../agent.py' is outside the sandbox folder`, and the answer says it
  cannot show the file. The script never opened it.
- `--model llama3.2:3b`: compare the step log with the one above. In Ollama, that model's template shows the tool
  list only next to the newest user message, so after the first tool result it may answer without reading the file.
  An answer that "quotes" a file no `read_file` line read is invented.

## Stop it

The script exits by itself after one goal, and nothing keeps running in this folder. Type `deactivate` to leave the
virtual environment, and run `docker compose stop` in `01-ollama-setup` when you finish. To free the disk space of the
second model: `docker compose exec ollama ollama rm qwen2.5:3b`.

## Common errors

- **`cannot connect to Ollama`:** nothing answers on port 11434. Start the container in `01-ollama-setup` and check
  with `curl http://localhost:11434/api/version`.
- **`HTTP 404: model 'qwen2.5:3b' not found`:** pull it (see "Start it"); the name must match `ollama list`.
- **`MAX_STEPS must be a whole number`:** write it as `MAX_STEPS=3 python3 agent.py '…'`, a whole number from 1 up.
- **The same call twice, then `error: repeated call`:** the model is looping. The repeat check stops the second run,
  and `MAX_STEPS` stops the loop.
- **`read_file` with a guessed name before `list_files`:** you see `error: no file 'refunds.txt' in the sandbox; call
  list_files to see the names`. The error tells the model what to do next, so the following step usually fixes it.
- **`no reply from Ollama within 120 seconds`:** the first call after a start loads the model, which is slow on a CPU.
  Run it again, or raise `--timeout`.
- **`ModuleNotFoundError: No module named 'pydantic'`:** activate `.venv` and run `pip install -r requirements.txt`.
