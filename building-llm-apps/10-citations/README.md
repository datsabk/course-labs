# 10-citations: make your RAG app cite its sources

Lesson: [Make Your RAG App Cite Its Sources, Hands-On](https://abhishekkothari.in/courses/building-llm-apps/rag-citations-and-grounding.html)

The RAG app from `09-rag-app`, changed so that every answer points to the chunks it came from, like footnotes:

- The retrieved chunks are numbered `[1]` to `[4]` in the prompt, each with its file name and section heading, and
  the model is told to write the number after each claim, like `[2]`.
- The reply is structured JSON, `{"answer": "...", "sources": [2]}`, constrained by a JSON schema in the `format`
  field and validated with pydantic, as in `04-structured-json`.
- Code checks the citations before you see the answer: every cited number must be one of the retrieved chunks, and
  each claim's key words should appear in the chunks it cites.
- If even the best chunk scores below a threshold (`--min-score`, default 0.5), the script answers
  `Not found in the documents` without calling the model at all.

| File | What it is |
| --- | --- |
| `ask_with_sources.py` | The app. Prints the 4 retrieved chunks with their scores, each attempt, then the answer, a Sources list (file name, section, quoted line) and the checks. Flags: `--min-score`, `--top-k`, `--show-prompt`, `--model`, `--index` |
| `citations.py` | The checks, in plain Python: the hard rules, the key-word check and the quote picker. `python3 citations.py` runs them on four fixed replies, without a model |
| `index.py` | The index step, the same script as `09-rag-app/index.py`: 34 chunks of the handbook into `index.json` |
| `rag.py` | `embed()`, `chat()` and `cosine()` as in `09-rag-app`; `chat()` also takes `fmt` for the `format` field |
| `data/handbook/` | The same six Markdown files of the Kettle and Leaf staff handbook as `09-rag-app/data/handbook` |
| `requirements.txt` | `requests==2.34.2` and `pydantic==2.14.4`, the same pins as `04-structured-json` |

**Port:** the scripts call the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with
`llama3.2:3b` and `nomic-embed-text` pulled (see `09-rag-app/README.md`). This folder does not need the other lab
folders.

## Start it

In this folder, set up the environment and build the index (it has its own copy of the handbook):

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 index.py data/handbook
```

You should see `cut 34 chunks`, `768 numbers each` and `Saved the chunks and their vectors to index.json`, as in
`09-rag-app`. The time varies; the counts do not.

## Check it

First the checks alone, with no model and no index:

```sh
python3 citations.py
```

You should see four example replies against the "Notice period" chunk. The output is fixed, because no model is
involved:

```text
Chunk [1] of 4: 06-leaving-the-company.md, "Notice period"

1. The notice period is one month for permanent staff [1].
   numbers ok; key words found in the cited chunk: 5 of 5: supported

2. The notice period is one month [5].
   rejected: cites [5], but only chunks [1] to [4] exist

3. Refunds are paid within 5 working days [1].
   numbers ok; key words found in the cited chunk: 1 of 6: weak support

4. Permanent staff have 7 days of notice [1].
   numbers ok; key words found in the cited chunk: 5 of 5: supported
   but: false. The chunk gives permanent staff one month; 7 days is for probation.
```

Example 4 is the honest limit: the citation checks out and every key word is in the chunk, yet the claim is wrong.

Then ask a question the handbook answers:

```sh
python3 ask_with_sources.py 'What is the notice period for resignation?'
```

You should see the question, the 4 retrieved chunks with their numbers and scores, the attempt lines, then the
answer with a bracketed marker and a Sources list. Scores, the order after chunk 1, the JSON spacing and the
answer's wording are illustrative and will vary:

```text
Question: What is the notice period for resignation?

Top 4 of 34 chunks (best score 0.741, threshold 0.50):
  [1] 0.741  06-leaving-the-company.md, "Notice period"
  [2] 0.702  06-leaving-the-company.md, "Leaving the company"
  [3] 0.655  06-leaving-the-company.md, "Your last weeks"
  [4] 0.561  06-leaving-the-company.md, "Final pay"
attempt 1: model replied: {"answer": "The notice period is one month for permanent staff, and 7 days during the first three months, the probation period [1].", "sources": [1]}
attempt 1: checks passed

Answer:
The notice period is one month for permanent staff, and 7 days during the first three months, the probation period [1].

Sources:
  [1] 06-leaving-the-company.md, "Notice period" (score 0.741)
      "The notice period is one month for permanent staff, and 7 days during your first three months, the probation period."

Checks: every cited number is one of the 4 retrieved chunks.
  claim 1 cites [1]: 11 of 11 key words found there
```

How to tell it worked: the answer says one month (7 days in probation), it carries a marker such as `[1]`, and the
Sources entry for that number names `06-leaving-the-company.md` and quotes the notice-period sentence. The quoted
line is chosen by code from the chunk's own text, so it is always a real line of the file.

Now a question the handbook does not cover:

```sh
python3 ask_with_sources.py 'Who won the 2011 cricket World Cup?'
python3 ask_with_sources.py 'Who won the 2011 cricket World Cup?' --min-score 0
```

You should see `Not found in the documents.` both times. The line in brackets under it says why: the best score was
below the threshold, so the model was not called, or (with `--min-score 0`, which turns the rule off) the model
itself found no answer in the 4 chunks. If your best score for the cricket question is above 0.50, the model is
called on the first run too and should refuse; if it answers anyway, the key-word check marks the claim
`<- weak support`, because no handbook chunk mentions cricket. See "Tune the threshold".

## Tune the threshold

The 0.5 default is a starting point for `nomic-embed-text` and this handbook, not a universal number. Ask five
questions the handbook answers and five it does not, read the `best score` of each, and pick `--min-score` between
the two groups. Too high, and real questions get refused; too low, and the model is asked about chunks that have
nothing to do with the question.

## Stop it

Both scripts exit by themselves, and nothing keeps running in this folder. Type `deactivate` to leave the virtual
environment, and run `docker compose stop` in `01-ollama-setup` when you finish. `index.json` can be deleted at any
time; `python3 index.py data/handbook` makes it again.

## Common errors

- **`cannot connect to Ollama at http://localhost:11434`:** nothing answers on port 11434. Start the container in
  `01-ollama-setup` and check with `curl http://localhost:11434/api/version`.
- **`HTTP 404` with `not found`:** a model is not pulled, or its name has a typo. The name must match
  `docker compose exec ollama ollama list`.
- **`index.json not found`:** run the index step first: `python3 index.py data/handbook`.
- **`attempt 1: rejected: ...` then `attempt 2: checks passed`:** the retry worked; the first reply broke a rule,
  for example it cited no chunk. Small models do this now and then.
- **`No answer shown: the citations did not check out after 2 attempts`:** both replies broke a rule, so the answer
  is not shown. Ask again, rephrase the question, or try `--show-prompt` to see what the model read.
- **`<- weak support, check it by hand`:** fewer than half of that claim's key words are in the chunks it cites. Read
  the chunk: the claim may come from elsewhere, or the model may have paraphrased it.
- **`ModuleNotFoundError: No module named 'pydantic'`:** activate `.venv` and run `pip install -r requirements.txt`.
