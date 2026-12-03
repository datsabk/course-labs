# 11-evals: evaluate your LLM app with a small test set

Lesson: [Evaluate Your LLM App with a Small Test Set](https://abhishekkothari.in/courses/building-llm-apps/evaluate-your-llm-app.html)

The RAG app from `10-citations`, plus a practice test for it: 20 questions with an answer key, a script that asks
the app every question and marks the answers, and a folder of saved runs so you can compare one setting with another.

- `testset.jsonl` holds 20 questions, one JSON object per line: 16 the handbook answers, each with the facts a good
  answer must contain and the file it comes from, and 4 it does not answer, which the app should refuse.
- `run_eval.py` scores each question twice. **Retrieval:** did a chunk of the expected file come back in the top-k
  chunks? **Answer:** does the answer contain every expected fact, or did the app refuse when it should?
- Every failure gets one label: `retrieval miss`, `ignored context` or `bad refusal`.
- Each run is saved as JSON in `runs/` and compared with the newest earlier run there.

| File | What it is |
| --- | --- |
| `run_eval.py` | The eval. Prints a pass/fail table, the retrieval hit rate, the answer pass rate and the failures, saves the run to `runs/` and compares it with the previous one. Flags: `--top-k`, `--min-score`, `--index`, `--testset`, `--model`, `--judge`, `--judge-model`, `--compare` |
| `testset.jsonl` | The 20 test questions. A fact lists the wordings it accepts with `\|`, for example `"18 days\|eighteen days"` |
| `scoring.py` | Reads the test set and holds the keyword check. `python3 scoring.py` runs the check on four fixed answers, without a model |
| `judge.py` | The optional judge: a local model grades an answer against the expected facts with a short rubric. `python3 judge.py` grades one fixed answer |
| `ask_with_sources.py` | The app under test, the same file as `10-citations/ask_with_sources.py`. Run it on one question to read a failure in full |
| `citations.py`, `rag.py`, `index.py` | The same files as in `10-citations` (34 chunks of the handbook into `index.json`) |
| `data/handbook/` | The same six Markdown files of the Kettle and Leaf staff handbook as `10-citations/data/handbook` |
| `requirements.txt` | `requests==2.34.2` and `pydantic==2.14.4`, the same pins as `10-citations` |

**Port:** the scripts call the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with
`llama3.2:3b` and `nomic-embed-text` pulled. This folder does not need the other lab folders.

## Start it

In this folder, set up the environment and build the index (it has its own copy of the handbook):

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 index.py data/handbook
```

You should see `cut 34 chunks`, `768 numbers each` and `Saved the chunks and their vectors to index.json`, as in
`10-citations`.

## Check it: the keyword check alone

```sh
python3 scoring.py
```

No model is involved, so you should see exactly this:

```text
1. Full-time staff get 18 days of paid annual leave [1].
   keyword check: pass   a person: right
2. Overtime is paid at time and a half [2].
   keyword check: fail, missing one and a half   a person: right, in a wording not listed
3. You can carry 15 days into the next year [1].
   keyword check: fail, missing 5, march   a person: wrong: 5 days, used by March
4. It is not 18 days of annual leave [1].
   keyword check: pass   a person: wrong, yet the keywords are there
```

Example 2 is why `q03` in the test set also accepts `time and a half`; example 4 is the limit of any keyword check.
Number 3 also shows that `5` is matched as a whole number: it is not found inside `15`.

## Check it: run the eval

```sh
python3 run_eval.py --top-k 4
```

It asks the app all 20 questions, so it takes a few minutes on a laptop CPU, and prints one row per question as it
goes. You should see a table, then a summary like this. Which questions fail, the time and the numbers are
illustrative and will vary with your machine and model; the row format does not:

```text
Evaluating 20 questions from testset.jsonl
Settings: top-k 4, min-score 0.50, llama3.2:3b, index.json (headings, size 800, overlap 100)

id    expected source            retrieved  answer  failure          detail
q01   01-welcome.md              yes        pass
...
q06   03-leave.md                yes        fail    ignored context  missing: two weeks
...
q16   06-leaving-the-company.md  no         fail    retrieval miss   retrieved: 04-pay-and-expenses.md, 02-working-hours.md, 01-welcome.md
q17   (should refuse)            -          pass                     refused before the model: best score 0.452
q18   (should refuse)            -          pass                     the model refused
...
q20   (should refuse)            -          fail    bad refusal      answered: Full-time staff get 18 days of paid annual leave [1].

20 questions in 214 s
Retrieval hit rate: 15 of 16 (94%), expected file in the top 4 chunks
Answer pass rate:   17 of 20 (85%), 16 to answer and 4 to refuse
Failures: 1 retrieval miss, 1 ignored context, 1 bad refusal
Saved this run to runs/20261203-150405-k4.json
No earlier run in runs/ to compare with yet.
```

How to tell it worked: 20 rows, the two rates, and a new file in `runs/`. `retrieved` is `-` for the 4 questions to
refuse, because they have no expected file. The hit rate counts only the 16 questions to answer; the pass rate
counts all 20.

Then change one setting and run it again:

```sh
python3 run_eval.py --top-k 1
```

You should see the numbers move and a comparison with the run before. The hit rate can only stay the same or fall,
never rise, because the top chunk is also one of the top 4. Numbers illustrative:

```text
Compared with runs/20261203-150405-k4.json, whose settings were:
  top-k 4, min-score 0.50, llama3.2:3b, index.json (headings, size 800, overlap 100)
  retrieval hit rate 15 -> 12 of 16, answer pass rate 17 -> 14 of 20
  q03: pass -> fail (retrieval miss)
  ...
```

## Read the failures

| Label | What it means | What to try |
| --- | --- | --- |
| `retrieval miss` | No chunk of the expected file was in the top-k, so the model never saw the fact | A larger `--top-k`, another chunk size, a rewording of the question |
| `ignored context` | The file was retrieved and the app answered, but an expected fact is missing | Read the answer; then a sharper rule, fewer chunks or a larger model. Or the fact's wording list is too narrow |
| `bad refusal` | It refused a question it could answer, or answered one it should refuse | `--min-score`, the refusal sentence in the rule; read the answer first |

To read one failure in full, ask the app that question on its own with the prompt printed:

```sh
python3 ask_with_sources.py 'How far ahead should I request a week of annual leave?' --show-prompt
```

## Compare chunk sizes

Chunk size is set in the index step, so write each index to its own file and point the eval at it:

```sh
python3 index.py data/handbook --size 400 --out index-400.json
python3 run_eval.py --index index-400.json
python3 index.py data/handbook --size 1200 --out index-1200.json
python3 run_eval.py --index index-1200.json
```

You should see the chunk count change in the index step, and each eval compared with the run before it. In headings
mode, `--size` only cuts sections longer than the size, so on this small handbook the numbers may move by only a
question or two. Use `--compare runs/<file>.json` to compare with a particular earlier run.

## The optional judge

```sh
python3 run_eval.py --judge
python3 run_eval.py --judge --judge-model qwen2.5:3b   # a different model, if you pulled it for 06-agent-loop
```

You should see an extra `judge` column (`pass`, `fail`, or `-` where the app did not answer) and a line naming the
questions where the judge and the keyword check disagree. Read those answers yourself: either check can be wrong.
The judge adds one model call for every question the app answered, so the run takes longer.

## What a saved run holds

Each file in `runs/` is one JSON object: `started`, `settings` (top-k, min-score, model, index and its chunking),
`summary` (hits, pass count, failures by label) and `results`, one entry per question with the retrieved chunk ids
and scores, the answer, the missing facts, the label and the time it took. Delete old runs whenever you like.

## Stop it

The scripts exit by themselves, and nothing keeps running in this folder. Type `deactivate` to leave the virtual
environment, and run `docker compose stop` in `01-ollama-setup` when you finish.

## Common errors

- **`cannot connect to Ollama at http://localhost:11434`:** nothing answers on port 11434. Start the container in
  `01-ollama-setup`. The run stops and saves nothing; start it again.
- **`index.json not found`:** run the index step first: `python3 index.py data/handbook`.
- **`Error: testset.jsonl line 7 ...`:** that line of the test set is not valid JSON or misses a field. Each line
  is one whole object on one line; a question to refuse has `"expected_source": null` and `"expected_facts": []`.
- **Every answer fails with `missing:`:** read one answer with `ask_with_sources.py`. A changed prompt can change
  the wording, and the facts' wording lists may need another `|` option.
- **`ModuleNotFoundError: No module named 'pydantic'`:** activate `.venv` and run `pip install -r requirements.txt`.
