# 05-tool-calling: LLM tool calling

Lesson: [LLM Tool Calling Explained with a Working Example](https://abhishekkothari.in/courses/building-llm-apps/llm-tool-calling.html)

A small script, `weather_tool.py`, that answers a weather question with one tool, `get_weather(city)`. It sends the
tool's description in the `tools` field of `/api/chat`. When the reply contains `tool_calls` instead of text, the
script checks the arguments, runs `get_weather` itself, appends the result as a message with role `tool`, and calls
the model again so it can write the final answer. The model never runs any code: your script does.

`get_weather` returns fixed fake data for five cities and makes no network call, so the tool's result is the same on
every run. Only the model's wording changes.

| File | What it is |
| --- | --- |
| `requirements.txt` | `requests==2.34.2` and `pydantic==2.14.4`, the same pins as `04-structured-json` |
| `weather_tool.py` | The tool description, the fake data, the argument check, the call to the model and the log lines |

**Port:** the script calls the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with
`llama3.2:3b` pulled. The model must support tools; `llama3.2:3b` does.

## Options

| Flag | What it does |
| --- | --- |
| (none) | Sends the `get_weather` tool with the question, runs any tool call and sends the result back |
| `--raw` | Also prints each reply's `message` object as raw JSON, so you can see `tool_calls` as Ollama sends it |
| `--no-tools` | Sends no tools, to compare: the model has no weather data and can only say so, or guess |
| `--model NAME` | Another model from `ollama list`; default `llama3.2:3b` |
| `--timeout N` | Seconds to wait for each reply; default 120 |

Fake data: Pune (rain showers, 24 °C, 80% chance of rain), Mumbai, Delhi, Bengaluru and London. Any other city gets
an `error` result that lists the five known cities.

## Start it

Check that Ollama is up first (in `01-ollama-setup`, `docker compose up -d` starts it):

```sh
curl http://localhost:11434/api/version     # prints a version, e.g. {"version":"0.40.19"}
```

Then, in this folder:

```sh
python3 -m venv .venv               # or reuse the .venv from 04-structured-json, which has the same packages
. .venv/bin/activate
pip install -r requirements.txt
python3 weather_tool.py 'Do I need an umbrella in Pune today?'
```

You should see something like this (the last line is the model's own wording and differs between runs and models):

```text
Question: Do I need an umbrella in Pune today?
[call 1] sending 2 messages to llama3.2:3b with 1 tool: get_weather
[call 1] model requested get_weather with {"city": "Pune"}
[call 1] get_weather returned {"city": "Pune", "condition": "rain showers", "temperature_c": 24, "chance_of_rain_percent": 80}
[call 2] sending 4 messages to llama3.2:3b with 1 tool: get_weather
[call 2] model answered with text
Answer: Yes, take an umbrella: Pune has rain showers today and an 80% chance of rain.
```

How to tell it worked: call 1 ends with a tool request instead of an answer, the `returned` line shows the fixed
Pune data, and the answer uses that data (rain, 80%). Call 2 sends 4 messages: the system prompt, your question, the
model's tool request and the tool result.

## Check it: the raw reply, no tools, and a city with no data

```sh
python3 weather_tool.py 'Do I need an umbrella in Pune today?' --raw
python3 weather_tool.py 'Do I need an umbrella in Pune today?' --no-tools
python3 weather_tool.py 'What is the weather in Atlantis?'
```

You should see:

- `--raw`: after call 1, a line like the one below. `content` is empty and `tool_calls` holds the request; the `id`
  is random on every run, and `arguments` is a JSON object, not a string.

  ```text
  [call 1] raw reply: {"role": "assistant", "content": "", "tool_calls": [{"id": "call_k3x9p2qa", "function": {"index": 0, "name": "get_weather", "arguments": {"city": "Pune"}}}]}
  ```

- `--no-tools`: one call, `with no tools`, and an answer straight away. The model has no weather data, so it should
  say it cannot know; if it states a forecast anyway, that forecast is invented.
- Atlantis: `get_weather returned {"error": "no weather data for 'Atlantis'", ...}`. The model reads the error and
  usually says it has no data for that city. It may instead try another city first, which uses call 2 for a tool
  request and call 3 for the answer.

The script allows at most 3 model calls. If the model still asks for a tool after that, it stops with
`Error: the model still wanted a tool after 3 calls`. That limit is the first safety rail of the agent loop in the
next lesson.

## Stop it

The script exits by itself after one question. Nothing keeps running in this folder. Type `deactivate` to leave the
virtual environment, and run `docker compose stop` in `01-ollama-setup` when you finish.

## Common errors

- **`cannot connect to Ollama`:** nothing answers on port 11434, usually because the container is stopped. Start it
  in `01-ollama-setup` and check with `curl http://localhost:11434/api/version`.
- **`HTTP 404: model '…' not found`:** the name must match `ollama list` exactly, tag included (`llama3.2:3b`).
- **`HTTP 400` ending in `does not support tools`:** the model you chose with `--model` was not trained for tool
  calling. Use `llama3.2:3b`, or another model that lists tools among its capabilities.
- **`invalid arguments for get_weather`** in a `returned` line: the model sent an argument the tool does not have
  (for example a `date`) or an empty city. The script did not run the function; it sent the error back so the
  model can correct the call. This is the check working, not a crash.
- **The `Answer:` line is JSON that looks like a tool call:** the model wrote the call as text in a shape Ollama
  could not read as a tool call. At temperature 0 a rerun usually gives the same reply, so rephrase the question.
- **`no reply from Ollama within 120 seconds`:** the first reply after a start loads the model, which is slow on a
  CPU. Run it again, or raise `--timeout`.
- **`ModuleNotFoundError: No module named 'pydantic'`:** activate `.venv` and run `pip install -r requirements.txt`
  in this folder.
- **`error: the following arguments are required: question`:** put the question in quotes after the script name.
