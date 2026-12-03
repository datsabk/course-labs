# 04-structured-json: structured JSON output

Lesson: [Get Structured JSON Output from an LLM, Hands-On](https://abhishekkothari.in/courses/building-llm-apps/structured-json-output.html)

A small extractor, `extract.py`, that reads one support email and gets back three fields a program can use: `name`,
`date` and `priority`. It sends the JSON schema in `schema.json` in the `format` field of `/api/chat`, so Ollama
constrains the reply to that shape. Then it checks the reply anyway: `json.loads` to parse it and the pydantic class
`Ticket` to check the fields and their types. If the check fails, it retries once with the error message, and after
two failed attempts it stops with a clear error.

| File | What it is |
| --- | --- |
| `requirements.txt` | `requests==2.34.2` (as in the earlier labs) and `pydantic==2.14.4` |
| `extract.py` | Builds the prompt, calls `/api/chat` with `format` and temperature 0, parses, validates and retries once |
| `schema.json` | The JSON schema sent to Ollama: `name` (string), `date` (string, format date), `priority` (low, medium or high), all required |
| `samples/email1.txt` | A clear email: a name, an exact date and an urgent request |
| `samples/email2.txt` | A vague email: "since last Tuesday", so there is no exact date to extract |

**Port:** the script calls the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv` (pydantic 2.14 needs 3.10), and the Ollama container from
`01-ollama-setup` running with `llama3.2:3b` pulled.

## Options

| Flag | What it does |
| --- | --- |
| (none) | Same as `--format schema`: sends `schema.json` in `format`, so the reply must have that shape |
| `--format json` | Sends `"format": "json"`: the reply is a JSON object, but the model picks the keys |
| `--format none` | Sends no `format`, only the request for JSON in the prompt: the reply may not be JSON |
| `--print-schema` | Prints the schema pydantic generates from the `Ticket` class (`Ticket.model_json_schema()`) and exits |
| `--model NAME` | Another model from `ollama list`; default `llama3.2:3b` |
| `--timeout N` | Seconds to wait for each reply; default 120 |

In every mode the prompt also contains the schema as text, so the model knows what each field means.

## Start it

Check that Ollama is up first (in `01-ollama-setup`, `docker compose up -d` starts it):

```sh
curl http://localhost:11434/api/version     # prints a version, e.g. {"version":"0.40.19"}
```

Then, in this folder:

```sh
python3 -m venv .venv               # or reuse the .venv from an earlier lab
. .venv/bin/activate
pip install -r requirements.txt     # ends with "Successfully installed ... pydantic-2.14.4 ..."
python3 extract.py samples/email1.txt
```

You should see something like this (the spacing of the raw reply and the model's choices can differ):

```text
Reading samples/email1.txt with llama3.2:3b, format: schema
attempt 1: model replied: {"name": "Priya Sharma", "date": "2026-11-28", "priority": "high"}
attempt 1: valid
Ticket(name='Priya Sharma', date=datetime.date(2026, 11, 28), priority='high')
```

The last line is a Python object, not text: `ticket.date` is a real `datetime.date` and `ticket.priority` is one of
the three allowed strings, so the rest of a program can use them directly.

## Check it: the three modes, a broken schema and a vague email

```sh
python3 extract.py samples/email1.txt --format json   # valid JSON, keys chosen by the model
python3 extract.py samples/email1.txt --format none   # only the prompt asks for JSON
python3 extract.py samples/email2.txt                 # "since last Tuesday": what date comes back?
python3 extract.py --print-schema                     # compare it with schema.json
```

You should see:

- `--format json` and `--format none`: often the same result, but not always. The prompt alone can bring back
  JSON inside a Markdown code fence or after a sentence, which fails with `not valid JSON: Expecting value: line 1
  column 1 (char 0)`; `"json"` mode can bring back other keys, which fails with `name: Field required`. Then you see
  attempt 2, with the error message sent back to the model.
- `samples/email2.txt`: a `Ticket` with a date in the right shape, but the email never gives a date. The schema
  requires one, so the model had to guess. Valid JSON can still hold wrong values.
- `--print-schema`: the same three properties, types and `required` list as `schema.json`, plus `title` fields and
  the class docstring as a `description` (but no description per field). In your own apps, send a schema generated
  from the class so the two cannot drift apart; this lab keeps a separate file so you can read and edit it.

To see the failure path, open `schema.json` and change `["low", "medium", "high"]` to `["P1", "P2", "P3"]`. Run
`python3 extract.py samples/email1.txt` again. Ollama now makes the model answer `P1`, `P2` or `P3`, which the
`Ticket` class rejects, so you should see (the `model replied` lines are left out here):

```text
attempt 1: invalid: priority: Input should be 'low', 'medium' or 'high'
attempt 2: invalid: priority: Input should be 'low', 'medium' or 'high'
Error: no valid result after 2 attempts. Last problem: priority: Input should be 'low', 'medium' or 'high'
If you edited schema.json, it no longer matches the Ticket class in extract.py.
```

Change the values back to `["low", "medium", "high"]` afterwards.

## Stop it

The script exits by itself after one email. Nothing keeps running in this folder. Type `deactivate` to leave the
virtual environment, and run `docker compose stop` in `01-ollama-setup` when you finish.

## Common errors

- **`cannot connect to Ollama`:** nothing answers on port 11434, usually because the container is stopped. Start it
  in `01-ollama-setup` and check with `curl http://localhost:11434/api/version`.
- **`HTTP 404: model '…' not found`:** the name must match `ollama list` exactly, tag included (`llama3.2:3b`).
- **`schema.json is not valid JSON`:** an edit broke the file, often a missing comma or quote. Undo the edit.
- **`Ollama answered HTTP ...` right after you edited `schema.json`:** the file is valid JSON, but probably not a
  schema Ollama can turn into rules, for example because of a misspelt `type`. Undo the edit.
- **`no reply from Ollama within 120 seconds`:** the first reply after a start loads the model, which is slow on a
  CPU. Run it again, or raise `--timeout`.
- **`ModuleNotFoundError: No module named 'pydantic'`:** activate `.venv` and run `pip install -r requirements.txt`
  in this folder; an environment from an earlier lab has only `requests`.
- **`error: give an email file`:** you ran `python3 extract.py` without a file. Pass one, for example
  `python3 extract.py samples/email1.txt`.
