# 03-chat-history: chat history and system prompts

Lesson: [Chat History and System Prompts, Hands-On](https://abhishekkothari.in/courses/building-llm-apps/chat-history-and-system-prompts.html)

A terminal chat, `chat.py`, that shows why a chatbot seems to remember you. Every call to `/api/chat` stands alone,
so the script keeps the conversation in a Python list called `messages` and sends the whole list each turn: a
system prompt first, then every user message and assistant reply. After each reply it prints how many messages it
sent and the token counts, so you can watch the context window fill up. Flags turn the history off, or trim it to the
last few turns.

| File | What it is |
| --- | --- |
| `requirements.txt` | The only dependency, `requests==2.34.2` (the same as `02-python-first-request`) |
| `chat.py` | The chat loop: `input()`, append your message, `POST /api/chat` with the full list, append the reply, repeat |

**Port:** the script calls the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with
`llama3.2:3b` pulled.

## Options

| Flag | What it does |
| --- | --- |
| (none) | History on: sends the system prompt and every earlier turn |
| `--no-history` | Sends only the system prompt and your newest message, so the model cannot see earlier turns (same as `--max-turns 0`) |
| `--max-turns N` | Sends the system prompt plus the last `N` turns (a turn is one message from you and one reply) |
| `--system "..."` | Replaces the default system prompt, `You are a patient SRE tutor. Answer in at most 3 sentences.` |
| `--num-ctx N` | The context window in tokens, sent as `options.num_ctx`; default 4096, Ollama's default on a CPU |
| `--model NAME` | Another model from `ollama list`; default `llama3.2:3b` |

In the chat, type `/history` to print the stored messages list, and `/bye` or Ctrl+D to quit.

## Start it

Check that Ollama is up first (in `01-ollama-setup`, `docker compose up -d` starts it):

```sh
curl http://localhost:11434/api/version     # prints a version, e.g. {"version":"0.40.19"}
```

Then, in this folder:

```sh
python3 -m venv .venv               # or reuse the .venv from 02-python-first-request
. .venv/bin/activate
pip install -r requirements.txt
python3 chat.py
```

You should see the line `Chatting with llama3.2:3b (num_ctx 4096). History: on, all turns.` and a `you>` prompt.
Type `My name is Asha.`, then `What is my name?`. A session looks like this (illustrative: the model's words and
the token numbers differ on every run):

```text
you> My name is Asha.
bot> Nice to meet you, Asha. I'm here to help you learn about site reliability engineering.
     [turn 1] sent 2 messages | tokens in 52 | tokens out 21 | context used 73 of 4096

you> What is my name?
bot> Your name is Asha.
     [turn 2] sent 4 messages | tokens in 88 | tokens out 7 | context used 95 of 4096
```

You should see the model answer with your name, `sent` go up by two each turn (2, 4, 6, ...), and `tokens in` grow
on every turn, because each call carries the whole conversation again.

## Check it: history off, trimming and the context window

```sh
python3 chat.py --no-history     # say "My name is Asha.", then ask "What is my name?"
python3 chat.py --max-turns 1    # say your name, ask one other question, then ask your name
python3 chat.py --num-ctx 512    # optional: a small window; chat for a few turns and watch "context used"
```

You should see:

- `--no-history`: the model usually says it does not know your name. `sent` stays at 2, `tokens in` stays about the
  same every turn, and from turn 2 the script prints
  `trimmed: 2 older messages not sent (the system prompt is always kept)` (the number grows each turn).
- `--max-turns 1`: by the third question the turn with your name is no longer sent, the `trimmed:` line appears,
  and the model no longer knows your name. It still follows the system prompt, because that is always sent.
- `--num-ctx 512`: `context used` approaches 512 within a few turns and the script prints a `warning: near the
  context limit` line. When the prompt no longer fits, Ollama itself drops the oldest messages it received (it keeps
  the system prompt and your newest message), so the model can forget early facts even though the script sent them.
- `/history` prints every stored message with its index and role: `[0] system`, `[1] user`, `[2] assistant`, ...

## Stop it

Type `/bye` or press Ctrl+D. Nothing keeps running in this folder: the conversation lived only in the script's
memory and is gone when it exits. Type `deactivate` to leave the virtual environment, and run `docker compose stop`
in `01-ollama-setup` when you finish.

## Common errors

- **`cannot connect to Ollama`:** nothing answers on port 11434, usually because the container is stopped. Start it
  in `01-ollama-setup` and check with `curl http://localhost:11434/api/version`. The script exits; start it again.
- **`HTTP 404: model '…' not found`:** the name must match `ollama list` exactly, tag included (`llama3.2:3b`).
- **`no reply from Ollama within 120 seconds`:** the first reply after a start loads the model, and a long history
  makes each reply slower on a CPU. The unanswered question is dropped from the history; ask again or raise `--timeout`.
- **The model ignores the system prompt now and then** (for example, four sentences instead of three): small models
  follow instructions most of the time, not always. That is normal, and your code should not rely on it.
- **`ModuleNotFoundError: No module named 'requests'`:** activate `.venv` and run `pip install -r requirements.txt`.
