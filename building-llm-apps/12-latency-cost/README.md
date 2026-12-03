# 12-latency-cost: measure LLM latency and cost, then reduce both

Lesson: [LLM Latency and Cost: Measure and Reduce Both](https://abhishekkothari.in/courses/building-llm-apps/llm-latency-and-cost.html)

`measure.py` sends the same handbook questions to the model, streamed, and times each one. For every run it prints
the latency, the time to first token and Ollama's own timing fields; at the end it prints the average and p95
latency, tokens per second, tokens in and out, and what those tokens would cost on a hosted API at made-up prices.

| File | What it is |
| --- | --- |
| `measure.py` | The measurement. Flags: `--runs`, `--model`, `--chunks`, `--chunk-size`, `--num-predict`, `--keep-alive`, `--cache`, `--warm`, `--price-in`, `--price-out`, `--raw` |
| `timing.py` | One streamed, timed call to `/api/chat`: the time to first token, the latency and Ollama's fields from the last chunk. `measure.py` imports it |
| `questions.jsonl` | 10 handbook questions, one JSON object per line, each with the file that answers it. Runs after the 10th start again at the first |
| `data/handbook/` | The same six Markdown files of the Kettle and Leaf staff handbook as `11-evals/data/handbook` |
| `requirements.txt` | `requests==2.34.2`, the same pin as the earlier labs |

**The context is a stand-in for retrieval.** Each question gets `--chunks` pieces (default 4, like top-k 4) of
`--chunk-size` characters (default 800) of the handbook, starting with the file that answers it. This lab measures
what chunks cost, not how well they are found, so it needs no index and no embedding model.

**Port:** the script calls the Ollama API on port 11434 at `http://localhost:11434`, which `01-ollama-setup`
publishes on 127.0.0.1 only. This lab starts no server and opens no port of its own.

**You need:** Python 3.10 or newer with `venv`, and the Ollama container from `01-ollama-setup` running with
`llama3.2:3b` pulled. This folder does not need the other lab folders.

## Start it

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

You should see pip end with `Successfully installed` and a list that includes `requests-2.34.2`.

## Check it: measure 10 runs

```sh
python3 measure.py --runs 10
```

The script first unloads the model (a request with no messages and `keep_alive` 0), so run 1 has to load it again.
Each run takes several seconds on a laptop CPU, and a row appears as each one finishes. You should see this layout;
the numbers here are illustrative and will differ on your machine, and rows 4 to 9 are trimmed:

```text
llama3.2:3b, 10 runs over 10 questions, 4 chunks of 800 characters, num_predict not set, keep_alive not set, cache off
Unloaded llama3.2:3b first, so run 1 starts cold (--warm skips this).

run  latency  1st token   load  prompt     gen    in  cached   out  tok/s
  1   12.61s      9.29s  3.48s   5.72s   3.22s   912       0    49   15.2
  2    8.98s      5.62s  0.04s   5.50s   3.31s   897      74    51   15.4
  3    9.20s      5.85s  0.04s   5.71s   3.25s   921      74    50   15.4
...
 10    8.75s      5.47s  0.04s   5.34s   3.27s   890      74    50   15.3

                                average       p95
latency                          9.24 s   12.61 s
time to first token              5.95 s    9.29 s
tokens per second                  15.3
tokens in per model call            900
tokens out per model call            49
Run 1 took 12.61 s, 3.48 s of it loading the model; runs 2 to 10 averaged 8.87 s.
Estimated hosted cost at $0.50 in and $1.50 out per million tokens (made-up example prices):
  these 10 requests $0.0052, per request $0.000524, per 10,000 requests $5.24
```

How to tell it worked: 10 rows, run 1 slower than the others by about its `load` time, and the summary. With 10
runs, p95 is simply the slowest run (nearest rank: the 10th of 10 sorted values), which is the cold one here.

What the columns mean (Ollama sends durations in nanoseconds; the script divides by 1e9 to print seconds):

| Column | Where it comes from |
| --- | --- |
| `latency` | Timed in Python with `time.perf_counter()`: from sending the request to the last chunk |
| `1st token` | Timed in Python: from sending the request to the first chunk with text |
| `load` | `load_duration`: loading the model into memory |
| `prompt` | `prompt_eval_duration`: reading the prompt tokens that were not cached |
| `gen` | `eval_duration`: writing the answer |
| `in` | `prompt_eval_count`: all tokens in, cached or not |
| `cached` | `prompt_eval_cached_count`: tokens in that Ollama reused from the previous request (0 if the field is missing) |
| `out` | `eval_count`: tokens out |
| `tok/s` | `eval_count / eval_duration * 1e9` |

`cached` can be above 0 from run 2 on, because every prompt starts with the same chat template and system rule. To
see Ollama's raw fields, add `--raw`: after each row it prints the last chunk of the reply without its message.

## Change one thing, then run again

Run each of these and compare its summary with the first run. Keep the same `--runs`, so the numbers compare.

```sh
python3 measure.py --runs 10 --chunks 1            # one chunk instead of four
python3 measure.py --runs 10 --chunk-size 400      # four smaller chunks
python3 measure.py --runs 10 --num-predict 20      # at most 20 tokens out
python3 measure.py --runs 20 --cache               # runs 11 to 20 repeat questions 1 to 10
python3 measure.py --runs 4 --keep-alive 0         # unload after every reply
python3 measure.py --runs 10 --warm                # start with the model already loaded
```

What you should see:

- `--chunks 1`: tokens in fall to roughly a third, and the time to first token falls with them. Some answers
  should become `I do not know`, because the fact was in a chunk you dropped; the sick leave question, for one, is
  answered after the first 800 characters of `03-leave.md`.
- `--num-predict 20`: `out` is at most 20 and most rows end with `cut off`; the summary counts them
  (`done_reason length`). A cap cuts answers mid-sentence; asking for short answers in the prompt is the gentler way.
- `--cache --runs 20`: runs 11 to 20 print `cache hit: no model call, 0 tokens`, the average latency roughly halves,
  and the cost covers only the 10 model calls. A real cache must also be cleared when the documents change.
- `--keep-alive 0`: every row has a large `load`, because the model is unloaded after each reply.
- `--warm` straight after another run: run 1 is no slower than the rest.

To try a smaller model, pull it once in `01-ollama-setup` with `docker compose exec ollama ollama pull llama3.2:1b`,
then run `python3 measure.py --runs 10 --model llama3.2:1b`. It should be faster; check its answers with the eval of
`11-evals` (`python3 run_eval.py --model llama3.2:1b`) before you switch.

The prices are made up. Change them with `--price-in` and `--price-out` (dollars per million tokens) to try a real
provider's published prices. The token counts come from llama3.2's tokenizer, and a hosted model counts the same
text differently, so treat the result as an estimate.

## Stop it

The script exits by itself, and nothing keeps running in this folder. Type `deactivate` to leave the virtual
environment, and run `docker compose stop` in `01-ollama-setup` when you finish. The model you loaded stays in
memory until its `keep_alive` runs out (5 minutes by default); `docker compose exec ollama ollama ps` lists it.

## Common errors

- **`Error: cannot connect to Ollama at http://localhost:11434`:** nothing answers on port 11434. Start the
  container in `01-ollama-setup` with `docker compose up -d`.
- **`Error: Ollama answered HTTP 404: ...`:** the model is not pulled. Run the `ollama pull` command the hint prints.
- **`Error: no reply from Ollama within 300 seconds`:** the machine is very slow or short of memory. Try
  `--chunks 1`, close other programs, or give Docker more memory.
- **Every row has a large `load`:** something unloads the model between requests: `--keep-alive 0`, or
  `OLLAMA_KEEP_ALIVE=0` in the Ollama container's environment.
- **`ModuleNotFoundError: No module named 'requests'`:** activate `.venv` and run `pip install -r requirements.txt`.
