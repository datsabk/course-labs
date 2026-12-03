# 08-embeddings: create embeddings locally with Ollama

Lesson: [Create Embeddings Locally with Ollama, Hands-On](https://abhishekkothari.in/courses/building-llm-apps/embeddings-locally-with-ollama.html)

An **embedding** is a list of numbers (a vector) that an embedding model computes for a text, so that texts with
similar meanings get vectors that point in similar directions. Here you get them from `nomic-embed-text` through
Ollama's `/api/embed` endpoint, compare them with cosine similarity, and save one vector for every chunk of the
handbook from `07-chunking`.

| File | What it is |
| --- | --- |
| `embed_demo.py` | Embeds `refund policy`, `money back rules` and `office parking` in one request, prints a vector's length and first numbers, and the cosine similarity of `refund policy` with the other two |
| `embed_chunks.py` | Chunks `../07-chunking/data/handbook` with `../07-chunking/chunk.py` (`--mode headings --size 800`, the previous lesson's 34 chunks), embeds them 32 per request and writes `embeddings.json` |
| `requirements.txt` | `requests==2.34.2`, the same pin as the earlier labs |

**Port:** the scripts call the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, the Ollama container from `01-ollama-setup` running, and the
`07-chunking` folder next to this one (it is, in the course-labs repo). No other model has to be loaded.

## Start it

Pull the embedding model once, in `01-ollama-setup` (with the container running). It is about 300 MB:

```sh
docker compose exec ollama ollama pull nomic-embed-text    # ends with "success"
```

Then, in this folder:

```sh
python3 -m venv .venv               # or reuse the .venv from an earlier lab: it has the same package
. .venv/bin/activate
pip install -r requirements.txt
python3 embed_demo.py
```

You should see something like this. The lines come from the script; the numbers are illustrative, and yours
will differ:

```text
Model: nomic-embed-text | 3 texts in one request -> 3 vectors
Each vector has 768 numbers
First 5 numbers for 'refund policy': 0.0153, 0.0402, -0.1617, -0.0146, 0.0569
Norm (its length as an arrow): 1.000

Cosine similarity with 'refund policy':
  0.712  money back rules
  0.418  office parking

Closest in meaning: 'money back rules'
```

How to tell it worked: there are 768 numbers per vector, the norm is 1.000 (Ollama returns unit-length vectors),
and `money back rules` is listed first with a clearly higher score than `office parking`, although it shares no
word with `refund policy`. Do not expect 0 for the unrelated phrase: compare the scores with each other.

## Check it: embed every chunk

```sh
python3 embed_chunks.py
```

You should see (the time varies; the counts do not):

```text
Read 34 chunks from 6 files in ../07-chunking/data/handbook (chunk.py --mode headings --size 800)
Embedding with nomic-embed-text, 32 chunks per request:
  batch 1/2: chunks 1-32 -> 32 vectors
  batch 2/2: chunks 33-34 -> 2 vectors
Done in 4.2 s: 34 vectors of 768 numbers
Saved to embeddings.json (model: nomic-embed-text, first id: 01-welcome.md#0)
```

Then check the file without printing 26,000 numbers:

```sh
python3 -c "import json; d = json.load(open('embeddings.json')); print(d['model'], len(d['chunks']), len(d['chunks'][0]['embedding']))"
```

You should see `nomic-embed-text 34 768`: the model, one record per chunk and 768 numbers in each vector. Each
record has `id` (source file `#` start offset, for example `05-customer-returns.md#137`), `source`, `section`,
`start`, `length`, `text` and `embedding`. The file also stores the model name and the task labels:
`nomic-embed-text` expects `search_document: ` in front of every stored text and `search_query: ` in front of
every question, so the code that searches this file must use the same model and the query label.

More to try:

- `python3 embed_chunks.py --batch-size 8`: five batches instead of two, and again 34 vectors.
- `python3 embed_demo.py --other "how to return a parcel" --other "annual leave"`: rank your own phrases.

## Stop it

Both scripts exit by themselves, and nothing keeps running in this folder. Type `deactivate` to leave the virtual
environment, and run `docker compose stop` in `01-ollama-setup` when you finish. `embeddings.json` (a few hundred
kilobytes) can be deleted at any time; `python3 embed_chunks.py` makes it again. If you change the model or the
chunks, run it again: vectors from different models cannot be compared.

## Common errors

- **`cannot connect to Ollama at http://localhost:11434`:** nothing answers on port 11434. Start the container in
  `01-ollama-setup` and check with `curl http://localhost:11434/api/version`.
- **`HTTP 404` with `not found`:** the model is not pulled, or the name has a typo. Pull it (see "Start it"); the
  name must match `docker compose exec ollama ollama list`.
- **`../07-chunking/data/handbook is not a folder`:** run the script in `08-embeddings`, next to `07-chunking`.
- **`no reply from Ollama within 120 seconds`:** the first request after a start loads the model, which is slow on
  a CPU. Run it again.
- **`vectors of different lengths`:** two vectors from different models were compared. Embed the documents and the
  question with the same model.
- **`ModuleNotFoundError: No module named 'requests'`:** activate `.venv` and run `pip install -r requirements.txt`.
