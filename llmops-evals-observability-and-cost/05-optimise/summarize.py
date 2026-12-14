"""Print a side-by-side summary of baseline, cached, and routed promptfoo runs."""
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

RUNS = [
    ("baseline", BASE_DIR / "results-baseline.json"),
    ("cached+trimmed", BASE_DIR / "results-cached.json"),
    ("routed+cached", BASE_DIR / "results-routed.json"),
]


def load_summary(path: Path) -> dict:
    """Aggregate pass rate, latency, tokens, cache hits, and cost from a promptfoo JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("results", {}).get("results", [])
    total_cases = len(rows)
    passed = sum(1 for r in rows if r.get("success"))
    total_ms = sum(int(r.get("latencyMs") or 0) for r in rows)

    prompt_tokens = 0
    completion_tokens = 0
    total_cost = 0.0
    cache_hits = 0

    for row in rows:
        resp = row.get("response") or {}
        usage = resp.get("tokenUsage") or {}
        prompt_tokens += int(usage.get("prompt") or 0)
        completion_tokens += int(usage.get("completion") or 0)
        total_cost += float(resp.get("cost") or 0.0)
        if resp.get("cached"):
            cache_hits += 1

    total_tokens = prompt_tokens + completion_tokens
    avg_ms = (total_ms / total_cases) if total_cases else 0.0
    pass_pct = (passed / total_cases * 100.0) if total_cases else 0.0

    return {
        "cases": total_cases,
        "passed": passed,
        "pass_pct": pass_pct,
        "avg_ms": avg_ms,
        "total_s": total_ms / 1000.0,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cache_hits": cache_hits,
        "cost": total_cost,
    }


def main() -> int:
    missing = [str(p.name) for _, p in RUNS if not p.is_file()]
    if missing:
        print(f"Missing result files: {', '.join(missing)}. Run ./compare.sh first.", file=sys.stderr)
        return 1

    print("")
    print("=== Optimisation Comparison (6 eval cases, illustrative local rates) ===")
    header = (
        f"{'Mode':<16} {'Pass Rate':<14} {'Avg Latency':>12} {'Total Time':>11} "
        f"{'In/Out Tokens':>15} {'Total Tok':>10} {'Cache Hits':>11} {'Est. Cost':>11}"
    )
    print(header)
    print("-" * len(header))

    rows_by_name = {}
    for label, path in RUNS:
        s = load_summary(path)
        rows_by_name[label] = s
        pass_str = f"{s['passed']}/{s['cases']} ({s['pass_pct']:.1f}%)"
        tok_split = f"{s['prompt_tokens']}/{s['completion_tokens']}"
        print(
            f"{label:<16} {pass_str:<14} {s['avg_ms']:>9.0f} ms {s['total_s']:>9.2f} s "
            f"{tok_split:>15} {s['total_tokens']:>10} {s['cache_hits']:>11} ${s['cost']:>9.6f}"
        )

    base = rows_by_name["baseline"]
    final = rows_by_name["routed+cached"]
    if base["avg_ms"] > 0 and base["total_tokens"] > 0:
        lat_drop = (1.0 - final["avg_ms"] / base["avg_ms"]) * 100.0
        tok_drop = (1.0 - final["total_tokens"] / base["total_tokens"]) * 100.0
        cost_drop = (1.0 - final["cost"] / base["cost"]) * 100.0 if base["cost"] > 0 else 0.0
        print("")
        print(
            f"Net change (baseline -> routed+cached): "
            f"latency {lat_drop:+.1f}% | tokens {tok_drop:+.1f}% | cost {cost_drop:+.1f}% | "
            f"pass rate {final['pass_pct']:.1f}% (was {base['pass_pct']:.1f}%)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
