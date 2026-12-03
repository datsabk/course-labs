"""Lab 12: measure the latency and token use of an LLM app, and estimate what a hosted API would charge.

Each run asks the model one question from questions.jsonl with timing.ask(): streamed, timed in Python, and with
Ollama's own fields from the last chunk. Then the script prints the average and p95 latency, tokens per second,
tokens in and out per model call, and the cost of those tokens at made-up example prices per million tokens.
It unloads the model first (a request with no messages and keep_alive 0), so that run 1 starts cold.

The context is a stand-in for retrieval: --chunks pieces of --chunk-size characters of the handbook, starting with
the file that answers the question. This lab measures what chunks cost, not how well they are found, so it needs no
index and no embedding model (09-rag-app does the real retrieval).

Run in this folder, with Ollama running and llama3.2:3b pulled:
    python3 measure.py --runs 10
    python3 measure.py --runs 10 --chunks 1           # one chunk instead of four: fewer tokens in
    python3 measure.py --runs 10 --num-predict 20     # cap the tokens out
    python3 measure.py --runs 20 --cache              # runs 11 to 20 repeat the 10 questions
    python3 measure.py --runs 4 --keep-alive 0        # unload after every reply: every run is cold
    python3 measure.py --runs 10 --model llama3.2:1b  # a smaller model (pull it first)
"""
import argparse
import json
import sys
import time
from pathlib import Path
from statistics import mean

from timing import OllamaError, ask, unload

CHAT_MODEL = "llama3.2:3b"              # the chat model from lesson 1
HERE = Path(__file__).resolve().parent
HANDBOOK = HERE / "data" / "handbook"
QUESTIONS = HERE / "questions.jsonl"

# Made-up example prices in US dollars per million tokens. They are not any provider's real prices.
PRICE_IN = 0.50
PRICE_OUT = 1.50

REFUSAL = "I do not know"
SYSTEM_RULE = (   # the rule of 09-rag-app
    "You answer questions from the staff of Kettle and Leaf, a small tea shop, using its staff handbook. "
    "Answer only from the context in the user's message. "
    f"If the answer is not in the context, reply exactly: {REFUSAL}. "
    "Do not use anything you know from elsewhere. Answer in one to three sentences."
)

HEADER = (f"{'run':>3}  {'latency':>7}  {'1st token':>9}  {'load':>5}  {'prompt':>6}  {'gen':>6}"
          f"  {'in':>4}  {'cached':>6}  {'out':>4}  {'tok/s':>5}")


def load_questions(path):
    """The (question, source file) pairs of questions.jsonl, one JSON object per line."""
    questions = []
    with path.open(encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                questions.append((item["question"], item["source"]))
            except (ValueError, KeyError) as error:
                sys.exit(f"Error: {path.name} line {number} needs a question and a source ({error})")
    if not questions:
        sys.exit(f"Error: {path.name} has no questions")
    return questions


def stand_in_chunks(source, count, size):
    """count pieces of size characters of the handbook, starting with the file that answers the question."""
    names = sorted(path.name for path in HANDBOOK.glob("*.md"))
    if source not in names:
        sys.exit(f"Error: {source} is not in {HANDBOOK}")
    start = names.index(source)
    order = names[start:] + names[:start]   # the answering file first, then the others, so each question differs
    text = "\n\n".join((HANDBOOK / name).read_text(encoding="utf-8") for name in order)
    return [text[i:i + size] for i in range(0, min(len(text), count * size), size)]


def build_messages(question, chunks):
    """The prompt of 09-rag-app: the rule, then the chunks numbered [1] to [n], then the question."""
    if not chunks:
        return [{"role": "system", "content": SYSTEM_RULE}, {"role": "user", "content": f"Question: {question}"}]
    context = "\n\n".join(f"[{number}]\n{chunk}" for number, chunk in enumerate(chunks, start=1))
    return [
        {"role": "system", "content": SYSTEM_RULE},
        {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {question}"},
    ]


def p95(values):
    """Nearest-rank 95th percentile: sort, then take the value at rank ceil(0.95 * n). For 10 values, the 10th."""
    ordered = sorted(values)
    rank = (95 * len(ordered) + 99) // 100   # ceil(95n / 100) in whole numbers
    return ordered[rank - 1]


def row(run, result):
    """One line of the table, printed as soon as the run finishes."""
    if result["cache_hit"]:
        return f"{run:>3}  {result['latency']:>6.2f}s  cache hit: no model call, 0 tokens"
    line = (f"{run:>3}  {result['latency']:>6.2f}s  {result['first_token']:>8.2f}s  {result['load']:>4.2f}s"
            f"  {result['prompt']:>5.2f}s  {result['gen']:>5.2f}s  {result['tokens_in']:>4}"
            f"  {result['tokens_cached']:>6}  {result['tokens_out']:>4}  {result['tokens_per_second']:>5.1f}")
    return line + ("  cut off" if result["done_reason"] == "length" else "")


def summary(results, args):
    """Averages, p95, tokens per second, tokens per model call and the estimated hosted cost."""
    calls = [result for result in results if not result["cache_hit"]]
    latencies = [result["latency"] for result in results]
    firsts = [result["first_token"] for result in results]
    print(f"\n{'':30}{'average':>9}{'p95':>10}")
    print(f"{'latency':30}{mean(latencies):>7.2f} s{p95(latencies):>8.2f} s")
    print(f"{'time to first token':30}{mean(firsts):>7.2f} s{p95(firsts):>8.2f} s")
    if calls:
        tokens_out = sum(result["tokens_out"] for result in calls)
        gen_seconds = sum(result["gen"] for result in calls)
        # All tokens out over all generation time: eval_count / eval_duration * 1e9, summed over the calls.
        print(f"{'tokens per second':30}{(tokens_out / gen_seconds if gen_seconds else 0.0):>7.1f}")
        print(f"{'tokens in per model call':30}{mean(r['tokens_in'] for r in calls):>7.0f}")
        print(f"{'tokens out per model call':30}{tokens_out / len(calls):>7.0f}")
    if len(results) > 1 and not results[0]["cache_hit"]:
        print(f"Run 1 took {results[0]['latency']:.2f} s, {results[0]['load']:.2f} s of it loading the model; "
              f"runs 2 to {len(results)} averaged {mean(latencies[1:]):.2f} s.")
    cut = sum(1 for result in calls if result["done_reason"] == "length")
    if cut:
        print(f"{cut} of {len(calls)} answers stopped at num_predict (done_reason length), cut off mid-answer.")
    if args.cache:
        print(f"Cache hits: {len(results) - len(calls)} of {len(results)} runs answered without the model.")

    cost = sum(r["tokens_in"] * args.price_in + r["tokens_out"] * args.price_out for r in calls) / 1_000_000
    per_request = cost / len(results)
    print(f"Estimated hosted cost at ${args.price_in:.2f} in and ${args.price_out:.2f} out per million tokens "
          "(made-up example prices):")
    print(f"  these {len(results)} requests ${cost:.4f}, per request ${per_request:.6f}, "
          f"per 10,000 requests ${per_request * 10_000:.2f}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure latency and tokens, and estimate a hosted cost.")
    parser.add_argument("--runs", type=int, default=10, help="how many requests to send (default: 10)")
    parser.add_argument("--model", default=CHAT_MODEL, help=f"the chat model (default: {CHAT_MODEL})")
    parser.add_argument("--chunks", type=int, default=4, help="stand-in chunks of context per question, "
                        "like top-k; 0 sends none (default: 4)")
    parser.add_argument("--chunk-size", type=int, default=800, help="characters per chunk (default: 800)")
    parser.add_argument("--num-predict", type=int, help="the most tokens the model may write (default: no cap)")
    parser.add_argument("--keep-alive", help="how long Ollama keeps the model loaded after each reply, such as "
                        "10m, 0 or -1 (default: the server's setting, 5m unless changed)")
    parser.add_argument("--cache", action="store_true", help="answer a repeated question from memory")
    parser.add_argument("--warm", action="store_true", help="do not unload the model before run 1")
    parser.add_argument("--price-in", type=float, default=PRICE_IN,
                        help=f"dollars per million tokens in (default: {PRICE_IN}, made up)")
    parser.add_argument("--price-out", type=float, default=PRICE_OUT,
                        help=f"dollars per million tokens out (default: {PRICE_OUT}, made up)")
    parser.add_argument("--raw", action="store_true", help="also print the last chunk of each reply")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.chunks < 0 or args.chunk_size < 1:
        parser.error("--chunks must be 0 or more and --chunk-size at least 1")
    if args.num_predict is not None and args.num_predict < 1:
        parser.error("--num-predict must be at least 1")

    questions = load_questions(QUESTIONS)
    print(f"{args.model}, {args.runs} runs over {len(questions)} questions, {args.chunks} chunks of "
          f"{args.chunk_size} characters, num_predict {args.num_predict or 'not set'}, "
          f"keep_alive {args.keep_alive or 'not set'}, cache {'on' if args.cache else 'off'}")
    cache = {}
    results = []
    try:
        if args.warm:
            print("--warm: the model was not unloaded, so run 1 may be warm too.")
        else:
            unload(args.model)
            print(f"Unloaded {args.model} first, so run 1 starts cold (--warm skips this).")
        print(f"\n{HEADER}")
        for run in range(1, args.runs + 1):
            question, source = questions[(run - 1) % len(questions)]   # after the last question, start again
            key = " ".join(question.lower().split())                    # same words, same key
            if args.cache and key in cache:
                start = time.perf_counter()
                answer = cache[key]
                latency = time.perf_counter() - start
                result = {"cache_hit": True, "answer": answer, "latency": latency, "first_token": latency}
            else:
                messages = build_messages(question, stand_in_chunks(source, args.chunks, args.chunk_size))
                result = ask(messages, args.model, args.num_predict, args.keep_alive)
                cache[key] = result["answer"]
            results.append(result)
            print(row(run, result), flush=True)
            if args.raw and not result["cache_hit"]:
                print(f"     {json.dumps(result['fields'])}")
    except OllamaError as error:
        print(f"Error: {error}")
        return 1
    summary(results, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
