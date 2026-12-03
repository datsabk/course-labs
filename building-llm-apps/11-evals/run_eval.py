"""Lab 11: evaluate the RAG app of 10-citations on a fixed test set, and save every run so you can compare runs.

For each question in testset.jsonl the script asks the app, as ask_with_sources.py does, and scores it twice:
    retrieved   did a chunk of the expected file come back in the top-k chunks?     -> retrieval hit rate
    answer      does the answer hold every expected fact (scoring.py), or, for a     -> answer pass rate
                question the handbook does not answer, did the app show no answer?
Every failure gets one label: retrieval miss (the expected file was not retrieved), ignored context (it was, the
app answered, but a fact is missing) or bad refusal (it refused a question it could answer, or answered one it
should refuse). Each run is saved to runs/ and compared with the newest earlier run there.

Run in this folder, after `python3 index.py data/handbook` (Ollama running, llama3.2:3b and nomic-embed-text pulled):
    python3 run_eval.py --top-k 4
    python3 run_eval.py --top-k 1                         # fewer chunks: watch the numbers move
    python3 run_eval.py --index index-400.json            # an index made with --size 400 --out index-400.json
    python3 run_eval.py --judge                           # also let a local model grade each answer
"""
import argparse
import json
import sys
import textwrap
import time
from pathlib import Path

from ask_with_sources import MIN_SCORE, TOP_K, ask_with_sources, load_index
from judge import judge
from rag import CHAT_MODEL, OllamaError
from scoring import load_testset, missing_facts

RUNS = Path("runs")
FAILURES = ("retrieval miss", "ignored context", "bad refusal")


def why_no_answer(result, min_score):
    """A short reason for a refused or rejected result."""
    if result["status"] == "rejected":
        return "no answer shown: the citations failed twice"
    if min_score > 0 and result["best_score"] < min_score:
        return f"refused before the model: best score {result['best_score']:.3f}"
    return "the model refused"


def evaluate(case, index, args):
    """Ask the app one question, quietly, and score it. Returns one row of results as a dict."""
    started = time.monotonic()
    result = ask_with_sources(case["question"], index, args.top_k, args.min_score, args.model,
                              log=lambda line: None)
    status, answer = result["status"], result["answer"]
    files = list(dict.fromkeys(chunk["source"] for _, chunk in result["retrieved"]))   # rank order, no repeats
    row = {"id": case["id"], "question": case["question"], "expected_source": case["expected_source"],
           "retrieved": [{"id": chunk["id"], "score": round(score, 3)} for score, chunk in result["retrieved"]],
           "status": status, "answer": answer if status == "answered" else "", "hit": None, "missing": [],
           "passed": False, "failure": None, "detail": "", "judge": None}

    if case["should_refuse"]:
        row["passed"] = status != "answered"             # refused, or no answer shown: nothing made up reached you
        if row["passed"]:
            row["detail"] = why_no_answer(result, args.min_score)
        else:
            row["failure"] = "bad refusal"
            row["detail"] = "answered: " + textwrap.shorten(answer, width=60, placeholder=" ...")
    else:
        row["hit"] = case["expected_source"] in files
        if status == "answered":
            row["missing"] = missing_facts(answer, case["expected_facts"])
        row["passed"] = status == "answered" and not row["missing"]
        if not row["passed"]:
            if not row["hit"]:
                row["failure"], row["detail"] = "retrieval miss", "retrieved: " + ", ".join(files)
            elif status == "answered":
                row["failure"] = "ignored context"
                row["detail"] = "missing: " + ", ".join(fact.split("|")[0] for fact in row["missing"])
            else:
                row["failure"], row["detail"] = "bad refusal", why_no_answer(result, args.min_score)
        if args.judge and status == "answered":
            verdict, reason = judge(case["question"], case["expected_facts"], answer, args.judge_model)
            row["judge"] = {"verdict": verdict, "reason": reason}
    row["seconds"] = round(time.monotonic() - started, 1)
    return row


def columns(with_judge):
    cols = [("id", 4), ("expected source", 25), ("retrieved", 9), ("answer", 6)]
    return cols + ([("judge", 5)] if with_judge else []) + [("failure", 15), ("detail", 0)]


def table_line(cells, cols):
    return "  ".join(str(cell).ljust(width) for cell, (_, width) in zip(cells, cols)).rstrip()


def cells(row, with_judge):
    hit = "-" if row["hit"] is None else ("yes" if row["hit"] else "no")
    out = [row["id"], row["expected_source"] or "(should refuse)", hit, "pass" if row["passed"] else "fail"]
    if with_judge:
        out.append(row["judge"]["verdict"] if row["judge"] else "-")
    return out + [row["failure"] or "", row["detail"]]


def summarise(rows):
    answerable = [row for row in rows if row["hit"] is not None]
    return {"hits": sum(row["hit"] for row in answerable), "answerable": len(answerable),
            "passed": sum(row["passed"] for row in rows), "total": len(rows),
            "failures": {name: sum(row["failure"] == name for row in rows) for name in FAILURES}}


def rate(part, whole):
    return f"{part} of {whole} ({100 * part / whole:.0f}%)" if whole else f"{part} of 0"


def describe(settings):
    """The settings of a run in one line, to print and to compare."""
    text = (f"top-k {settings['top_k']}, min-score {settings['min_score']:.2f}, {settings['model']}, "
            f"{settings['index']}")
    chunking = settings.get("chunking")
    if chunking:
        text += f" ({chunking.get('mode')}, size {chunking.get('size')}, overlap {chunking.get('overlap')})"
    if settings.get("judge_model"):
        text += f", judge {settings['judge_model']}"
    return text


def newest_run():
    """The newest saved run in runs/, or None. The file names start with the time, so they sort by age."""
    return max(RUNS.glob("*.json"), default=None) if RUNS.is_dir() else None


def compare(run, path):
    """Print how this run differs from an earlier one: the two rates, and every question that changed."""
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        before = {row["id"]: row for row in old["results"]}
        new, prev, settings = run["summary"], old["summary"], describe(old["settings"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"\nCould not read {path} to compare with: {error}")
        return
    print(f"\nCompared with {path}, whose settings were:\n  {settings}")
    print(f"  retrieval hit rate {prev['hits']} -> {new['hits']} of {new['answerable']}, "
          f"answer pass rate {prev['passed']} -> {new['passed']} of {new['total']}")
    if set(before) != {row["id"] for row in run["results"]}:
        print("  the two runs used different questions: compare question by question, not the totals")
    changed = [row for row in run["results"] if row["id"] in before and before[row["id"]]["passed"] != row["passed"]]
    for row in changed:
        then, now = ("pass", "fail") if before[row["id"]]["passed"] else ("fail", "pass")
        print(f"  {row['id']}: {then} -> {now}" + (f" ({row['failure']})" if row["failure"] else ""))
    if not changed:
        print("  no question changed between pass and fail")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the test set against the RAG app and save the results.")
    parser.add_argument("--top-k", type=int, default=TOP_K, help=f"chunks to retrieve per question (default: {TOP_K})")
    parser.add_argument("--min-score", type=float, default=MIN_SCORE,
                        help=f"refuse without calling the model below this best score; 0 turns it off "
                             f"(default: {MIN_SCORE})")
    parser.add_argument("--model", default=CHAT_MODEL, help=f"the app's chat model (default: {CHAT_MODEL})")
    parser.add_argument("--index", type=Path, default=Path("index.json"),
                        help="the file written by index.py (default: index.json)")
    parser.add_argument("--testset", type=Path, default=Path("testset.jsonl"),
                        help="the test set, one JSON object per line (default: testset.jsonl)")
    parser.add_argument("--judge", action="store_true", help="also let a local model grade each answer")
    parser.add_argument("--judge-model", default=CHAT_MODEL, help=f"the judge's model (default: {CHAT_MODEL})")
    parser.add_argument("--compare", type=Path, help="a saved run to compare with (default: the newest in runs/)")
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be at least 1")

    cases = load_testset(args.testset)
    index = load_index(args.index)
    settings = {"testset": str(args.testset), "index": str(args.index), "chunking": index.get("chunking"),
                "top_k": args.top_k, "min_score": args.min_score, "model": args.model,
                "judge_model": args.judge_model if args.judge else None}
    earlier = args.compare or newest_run()             # chosen before this run is saved
    print(f"Evaluating {len(cases)} questions from {args.testset}")
    print(f"Settings: {describe(settings)}\n")
    cols = columns(args.judge)
    print(table_line([name for name, _ in cols], cols))

    rows, started, started_at = [], time.monotonic(), time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        for case in cases:
            rows.append(evaluate(case, index, args))
            print(table_line(cells(rows[-1], args.judge), cols), flush=True)
    except (OllamaError, ValueError) as error:          # ValueError: a broken index.json or mixed vector lengths
        print(f"Error: {error}\nNothing was saved.")
        return 1

    summary = summarise(rows)
    chunks = "chunk" if args.top_k == 1 else "chunks"
    print(f"\n{len(rows)} questions in {time.monotonic() - started:.0f} s")
    print(f"Retrieval hit rate: {rate(summary['hits'], summary['answerable'])}, "
          f"expected file in the top {args.top_k} {chunks}")
    print(f"Answer pass rate:   {rate(summary['passed'], summary['total'])}, "
          f"{summary['answerable']} to answer and {summary['total'] - summary['answerable']} to refuse")
    print("Failures: " + ", ".join(f"{count} {name}" for name, count in summary["failures"].items()))
    if args.judge:
        disagree = [row["id"] for row in rows
                    if row["judge"] and row["judge"]["verdict"] != ("pass" if row["passed"] else "fail")]
        print("Judge and keyword check disagree on: " + (", ".join(disagree) + ". Read those answers yourself."
                                                         if disagree else "none"))

    run = {"started": started_at, "settings": settings, "summary": summary, "results": rows}
    RUNS.mkdir(exist_ok=True)
    path = RUNS / f"{time.strftime('%Y%m%d-%H%M%S')}-k{args.top_k}.json"
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved this run to {path}")
    if earlier:
        compare(run, earlier)
    else:
        print("No earlier run in runs/ to compare with yet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
