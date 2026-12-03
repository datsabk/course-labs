"""Lab 14: read the JSON log lines that traced_ask.py writes and summarise them.

It prints the request count, the outcomes, the average and p95 latency, the average time of each span, the tokens
in and out, the tokens per day against a daily budget, and every request whose prompt is bigger than a limit: the
runaway prompts. Standard library only; it never calls the model.

Run in this folder, after a few `python3 traced_ask.py '...'` runs:
    python3 summarize_logs.py
    python3 summarize_logs.py --max-prompt-tokens 1000 --daily-budget 5000
"""
import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

MAX_PROMPT_TOKENS = 1500    # a request with more tokens in than this is flagged as a runaway prompt
DAILY_BUDGET = 100_000      # tokens in plus out per day (UTC); a day above it is flagged


def read_log(path):
    """The log lines as dicts, and how many lines could not be read (for example one cut short by Ctrl+C)."""
    records, unreadable = [], 0
    with path.open(encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                unreadable += 1
                continue
            if isinstance(record, dict):
                records.append(record)
            else:
                unreadable += 1
    return records, unreadable


def p95(values):
    """Nearest rank, as in 12-latency-cost: the value that 95 in 100 of the sorted values are at or under."""
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def tokens(record, field):
    value = record.get(field)
    return value if isinstance(value, int) else 0   # an error line has no token counts


def row(label, value):
    print(f"{label:<22}{value}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarise the JSON log lines of traced_ask.py.")
    parser.add_argument("--log", type=Path, default=Path("logs/app.jsonl"),
                        help="the log file (default: logs/app.jsonl)")
    parser.add_argument("--max-prompt-tokens", type=int, default=MAX_PROMPT_TOKENS,
                        help=f"flag requests with more tokens in than this (default: {MAX_PROMPT_TOKENS:,})")
    parser.add_argument("--daily-budget", type=int, default=DAILY_BUDGET,
                        help=f"flag days with more tokens in plus out than this (default: {DAILY_BUDGET:,})")
    args = parser.parse_args()
    if args.max_prompt_tokens < 1 or args.daily_budget < 1:
        parser.error("--max-prompt-tokens and --daily-budget must be at least 1")
    if not args.log.is_file():
        print(f"Error: {args.log} not found. Ask a question first: python3 traced_ask.py 'What is the leave policy?'")
        return 1
    records, unreadable = read_log(args.log)
    if not records:
        print(f"Error: {args.log} holds no readable log lines.")
        return 1

    print(f"Read {len(records)} log lines from {args.log}" + (f", skipped {unreadable} unreadable" if unreadable else ""))
    print()
    replied = [r for r in records if r.get("outcome") in ("answered", "refused")]   # the model replied
    outcomes = Counter(str(r.get("outcome", "unknown")) for r in records)
    row("requests", len(records))
    row("outcomes", ", ".join(f"{name} {count}" for name, count in sorted(outcomes.items())))
    if replied:   # latency of the requests that got a reply; a refused connection fails in milliseconds
        latencies = [r.get("latency_ms", 0) / 1000 for r in replied]
        row("average latency", f"{statistics.mean(latencies):.2f} s")
        row("p95 latency", f"{p95(latencies):.2f} s")
        for name in ("retrieve", "generate"):
            times = [s.get("duration_ms", 0) / 1000 for r in replied for s in r.get("spans", [])
                     if s.get("name") == name]
            if times:
                row(f"average {name}", f"{statistics.mean(times):.2f} s")
    tokens_in = sum(tokens(r, "prompt_tokens") for r in records)
    tokens_out = sum(tokens(r, "completion_tokens") for r in records)
    row("tokens in", f"{tokens_in:,}")
    row("tokens out", f"{tokens_out:,}")
    if replied:
        row("tokens per request", f"{(tokens_in + tokens_out) / len(replied):,.0f}")

    per_day = defaultdict(lambda: [0, 0])               # day -> [requests, tokens in plus out]
    for r in records:
        day = str(r.get("ts", ""))[:10] or "unknown"     # "2026-12-03T10:15:42.318+00:00" -> "2026-12-03"
        per_day[day][0] += 1
        per_day[day][1] += tokens(r, "prompt_tokens") + tokens(r, "completion_tokens")
    print(f"\nTokens per day (UTC), budget {args.daily_budget:,}:")
    for day in sorted(per_day):
        count, used = per_day[day]
        flag = "  <- over budget" if used > args.daily_budget else ""
        print(f"  {day}  {count:>4} requests  {used:>9,} tokens  {used / args.daily_budget:6.1%}{flag}")

    big = [r for r in records if tokens(r, "prompt_tokens") > args.max_prompt_tokens]
    print(f"\nRequests over {args.max_prompt_tokens:,} prompt tokens: {len(big) or 'none'}")
    for r in big:
        print(f"  {str(r.get('ts', '?'))[:19]}  {r.get('request_id', '?')}  prompt_tokens "
              f"{tokens(r, 'prompt_tokens'):,}  top_k {r.get('top_k', '?')}  {r.get('prompt_version', '?')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
