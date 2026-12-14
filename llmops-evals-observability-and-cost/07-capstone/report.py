"""Print the final before-and-after scorecard comparing v1 and v2 across quality, latency, and cost."""
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv(env_path: Path) -> None:
    """Populate unset environment variables from a local .env file."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_eval_summary(path: Path) -> dict:
    """Aggregate pass rate, latency, tokens, and illustrative cost from a promptfoo JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = (data.get("results") or {}).get("results") or []
    total = len(rows)
    passed = sum(1 for r in rows if r.get("success"))
    total_ms = sum(int(r.get("latencyMs") or 0) for r in rows)

    prompt_tokens = 0
    completion_tokens = 0
    total_cost = 0.0
    for row in rows:
        resp = row.get("response") or {}
        usage = resp.get("tokenUsage") or {}
        prompt_tokens += int(usage.get("prompt") or 0)
        completion_tokens += int(usage.get("completion") or 0)
        total_cost += float(resp.get("cost") or 0.0)

    return {
        "cases": total,
        "passed": passed,
        "pass_pct": (passed / total * 100.0) if total else 0.0,
        "avg_ms": (total_ms / total) if total else 0.0,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "cost": total_cost,
        "cost_per_1k": (total_cost / total * 1000.0) if total else 0.0,
    }


def fetch_langfuse_snapshot() -> tuple[int, float, float] | None:
    """Fetch today's generation count, total cost, and mean online-quality from Langfuse."""
    pub = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    sec = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
    if not pub or not sec:
        return None
    token = base64.b64encode(f"{pub}:{sec}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}"}
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
    end = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).isoformat().replace("+00:00", "Z")

    def query(q: dict) -> list[dict]:
        encoded = urllib.parse.urlencode({"query": json.dumps(q)})
        req = urllib.request.Request(f"{base_url}/api/public/v2/metrics?{encoded}", headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8")).get("data", [])

    try:
        obs_rows = query({
            "view": "observations",
            "metrics": [{"measure": "count", "aggregation": "count"}, {"measure": "totalCost", "aggregation": "sum"}],
            "filters": [{"column": "type", "operator": "=", "value": "GENERATION", "type": "string"}],
            "fromTimestamp": start,
            "toTimestamp": end,
        })
        score_rows = query({
            "view": "scores-numeric",
            "metrics": [{"measure": "value", "aggregation": "avg"}],
            "filters": [{"column": "name", "operator": "=", "value": "online-quality", "type": "string"}],
            "fromTimestamp": start,
            "toTimestamp": end,
        })
    except (urllib.error.URLError, json.JSONDecodeError):
        return None

    gens = int(obs_rows[0].get("count_count") or 0) if obs_rows else 0
    cost = float(obs_rows[0].get("sum_totalCost") or 0.0) if obs_rows else 0.0
    avg_q = float(score_rows[0].get("avg_value") or 0.0) if score_rows else 0.0
    return gens, cost, avg_q


def count_yaml_cases(path: Path) -> int:
    """Count top-level test entries in tests.yaml."""
    if not path.is_file():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("- description:"))


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    v1_path = BASE_DIR / "results-v1.json"
    v2_path = BASE_DIR / "results-v2.json"
    if not v1_path.is_file() or not v2_path.is_file():
        print("Missing results-v1.json or results-v2.json. Run ./capstone.sh first.", file=sys.stderr)
        return 1

    v1 = load_eval_summary(v1_path)
    v2 = load_eval_summary(v2_path)
    dataset_count = count_yaml_cases(BASE_DIR / "tests.yaml")

    print("")
    print("=== Capstone LLMOps Scorecard: v1 (Before) vs v2 (After) ===")
    print(f"{'Version':<14} {'Pass Rate':<16} {'Avg Latency':>12} {'In/Out Tokens':>15} {'Suite Cost':>12} {'Per 1k Req':>12}")
    print("-" * 85)
    for label, s in (("v1 (before)", v1), ("v2 (after)", v2)):
        pass_str = f"{s['passed']}/{s['cases']} ({s['pass_pct']:.1f}%)"
        tok_str = f"{s['prompt_tokens']}/{s['completion_tokens']}"
        print(
            f"{label:<14} {pass_str:<16} {s['avg_ms']:>9.0f} ms {tok_str:>15} "
            f"${s['cost']:>10.6f} ${s['cost_per_1k']:>10.4f}"
        )

    if v1["avg_ms"] > 0 and v1["cost"] > 0:
        lat_change = (v2["avg_ms"] - v1["avg_ms"]) / v1["avg_ms"] * 100.0
        cost_change = (v2["cost"] - v1["cost"]) / v1["cost"] * 100.0
        print("")
        print(
            f"Delta (v1 -> v2): pass rate {v2['pass_pct'] - v1['pass_pct']:+.1f} pp | "
            f"avg latency {lat_change:+.1f}% | cost {cost_change:+.1f}% (illustrative USD)"
        )

    snapshot = fetch_langfuse_snapshot()
    if snapshot is not None:
        gens, spend, avg_q = snapshot
        print(
            f"Langfuse (today UTC): {gens} traced generations | "
            f"mean online-quality={avg_q:.2f} | total spend=${spend:.6f}"
        )
    print(f"Golden dataset: tests.yaml now contains {dataset_count} test case(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
