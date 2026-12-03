# 09-rag-app: build a RAG app over your own documents

Lesson: [Build a RAG App over Your Own Documents](https://abhishekkothari.in/courses/building-llm-apps/build-a-rag-app.html)

A **RAG app** (retrieval-augmented generation) first finds the passages of your documents that best match a question,
then asks the chat model to answer from those passages only. It works in two steps:

- **The index step** (`index.py`, run once): load the documents, cut them into chunks, embed every chunk with
  `nomic-embed-text`, and store the chunks and their vectors in one local file, `index.json`. At this size no
  separate vector database is needed.
- **The ask step** (`ask.py`, every question): embed the question, rank the chunks by cosine similarity, take the
  top 4, and send the chat model `llama3.2:3b` a prompt with a rule, the 4 chunks and the question.

| File | What it is |
| --- | --- |
| `index.py` | The index step. Chunks a folder of `.md` or `.txt` files with the code of `07-chunking/chunk.py` (default `--mode headings --size 800 --overlap 100`), embeds the chunks 32 per request and writes `index.json` |
| `ask.py` | The ask step. Prints the retrieved chunks with their scores, then the answer. Flags: `--top-k`, `--no-rag` (the model alone), `--show-prompt`, `--model`, `--index` |
| `rag.py` | The shared parts: `embed()`, `chat()` and `cosine()`, the same calls as in `08-embeddings` and `02-python-first-request` |
| `data/handbook/` | The same six Markdown files of the Kettle and Leaf staff handbook as `07-chunking/data/handbook` |
| `requirements.txt` | `requests==2.34.2`, the same pin as the earlier labs |

**Port:** the scripts call the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with both
models pulled. This folder does not need the other lab folders.

## Start it

Pull the two models once, in `01-ollama-setup` (with the container running). Skip any you already have:

```sh
docker compose exec ollama ollama pull llama3.2:3b         # the chat model, about 2 GB
docker compose exec ollama ollama pull nomic-embed-text    # the embedding model, about 300 MB
```

Then, in this folder, build the index:

```sh
python3 -m venv .venv               # or reuse the .venv from an earlier lab: it has the same package
. .venv/bin/activate
pip install -r requirements.txt
python3 index.py data/handbook
```

You should see (the time varies; the counts do not):

```text
Loaded 6 files from data/handbook and cut 34 chunks (--mode headings --size 800 --overlap 100)
Embedded 34 chunks with nomic-embed-text in 4.3 s, 768 numbers each
Saved the chunks and their vectors to index.json
```

How to tell it worked: 34 chunks, the same count as in lessons 7 and 8, and a new `index.json` of a few hundred
kilobytes. It stores every chunk's `id` (source file `#` start offset), `source`, `section`, `start`, `length`,
`text` and `embedding`, plus the embedding model's name and task labels, so `ask.py` embeds questions the same way.

## Check it: ask questions

```sh
python3 ask.py 'How many days do I have to return an item?'
```

You should see the question, then the 4 retrieved chunks, best first, each with its cosine score, its id and the
start of its text, and then the answer. Scores and the order are illustrative here, and the answer's wording varies:

```text
Question: How many days do I have to return an item?

Top 4 of 34 chunks from index.json:
  1. 0.781  05-customer-returns.md#137
     ## The return window Customers can return unopened tea within 30 days of delivery for a full ...
  2. 0.702  05-customer-returns.md#620
     ## Refunds When the parcel arrives, the warehouse checks it and marks the order as returned. ...
  ...

Answer from llama3.2:3b, with the 4 chunks above as context:
Customers can return unopened tea within 30 days of delivery for a full refund.
(tokens in: 352, tokens out: 18)
```

How to tell it worked: `05-customer-returns.md#137` (the section "The return window") is among the 4 chunks, and
the answer says 30 days from delivery, for unopened tea.

Then try a question the handbook does not answer, and the model alone:

```sh
python3 ask.py 'Who won the 2011 cricket World Cup?'                    # expect: I do not know
python3 ask.py 'Who won the 2011 cricket World Cup?' --no-rag           # the model answers from memory
python3 ask.py 'How many days of paid sick leave do I get?'             # 8 days, from 03-leave.md
python3 ask.py 'How many days of paid sick leave do I get?' --no-rag    # a guess: it has never seen the handbook
```

The cricket question still prints 4 chunks, because top-k always returns the k best, but none is about cricket, so
the answer should be `I do not know`. A 3B model sometimes breaks the rule; the next lab adds a refusal in code.

## Tune and debug

- `python3 ask.py 'Who pays the return postage?' --top-k 1`: only the best chunk reaches the model. Is it the
  "Refunds" chunk, which holds the answer? If not, that is a **retrieval failure**: the model never saw the fact.
- `--show-prompt`: prints the exact prompt (the system rule, the numbered chunks, the question). If the right chunk
  is there and the answer is still wrong, that is a **generation failure**: change the rule, send fewer chunks or
  try a bigger model.
- `python3 index.py data/handbook --size 300`: smaller chunks, so more of them. Ask the same questions and compare
  the chunks, then run `python3 index.py data/handbook` again to go back to the default.
- Your own documents: put `.md` or `.txt` files in a folder and run `python3 index.py path/to/folder`. It replaces
  `index.json`; add `--out mine.json` and use `python3 ask.py '...' --index mine.json` to keep both.

## Stop it

Both scripts exit by themselves, and nothing keeps running in this folder. Type `deactivate` to leave the virtual
environment, and run `docker compose stop` in `01-ollama-setup` when you finish. `index.json` can be deleted at any
time; `python3 index.py data/handbook` makes it again. Rebuild it whenever you change the documents, the chunk
settings or the embedding model.

## Common errors

- **`cannot connect to Ollama at http://localhost:11434`:** nothing answers on port 11434. Start the container in
  `01-ollama-setup` and check with `curl http://localhost:11434/api/version`.
- **`HTTP 404` with `not found`:** a model is not pulled, or its name has a typo. Pull it (see "Start it"); the name
  must match `docker compose exec ollama ollama list`.
- **`index.json not found`:** run the index step first: `python3 index.py data/handbook`.
- **`data/handbook is not a folder`:** run the scripts in `09-rag-app`.
- **`no reply from Ollama within ... seconds`:** the first request after a start loads the model, which is slow on
  a CPU. Run it again.
- **`ModuleNotFoundError: No module named 'requests'`:** activate `.venv` and run `pip install -r requirements.txt`.
