"""Check today's illustrative LLM spend per feature and per user via Langfuse Metrics API v2."""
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

DAILY_FEATURE_BUDGET_USD = 0.0050  # illustrative daily budget per feature
DAILY_USER_BUDGET_USD = 0.0050     # illustrative daily budget per user
USERS_TO_CHECK = ["alice", "bob", "carol"]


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


def query_metrics(base_url: str, auth_header: str, query_obj: dict) -> list[dict]:
    """Query GET /api/public/v2/metrics with a JSON query parameter."""
    encoded = urllib.parse.urlencode({"query": json.dumps(query_obj)})
    req = urllib.request.Request(
        f"{base_url}/api/public/v2/metrics?{encoded}",
        headers={"Authorization": auth_header},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8")).get("data", [])


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    pub = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    sec = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
    if not pub or not sec:
        print("Missing LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY. Copy .env.example to .env.", file=sys.stderr)
        return 1

    token = base64.b64encode(f"{pub}:{sec}".encode("utf-8")).decode("ascii")
    auth_header = f"Basic {token}"

    now = datetime.now(timezone.utc)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_of_day = start_of_day + timedelta(days=1)

    feature_query = {
        "view": "observations",
        "metrics": [
            {"measure": "count", "aggregation": "count"},
            {"measure": "totalTokens", "aggregation": "sum"},
            {"measure": "totalCost", "aggregation": "sum"},
        ],
        "dimensions": [{"field": "tags"}],
        "filters": [
            {"column": "type", "operator": "=", "value": "GENERATION", "type": "string"},
        ],
        "fromTimestamp": start_of_day.isoformat().replace("+00:00", "Z"),
        "toTimestamp": end_of_day.isoformat().replace("+00:00", "Z"),
    }

    try:
        feature_rows = query_metrics(base_url, auth_header, feature_query)
    except urllib.error.URLError as exc:
        print(f"Could not query Langfuse Metrics API at {base_url}: {exc}", file=sys.stderr)
        return 1

    print("== Spend by feature tag (today UTC, illustrative USD) ==")
    alerts = 0
    for row in feature_rows:
        tags = row.get("tags") or ["untagged"]
        count = int(row.get("count_count") or 0)
        tokens = int(row.get("sum_totalTokens") or 0)
        cost = float(row.get("sum_totalCost") or 0.0)
        per_req = cost / count if count else 0.0
        status = "ALERT" if cost > DAILY_FEATURE_BUDGET_USD else "OK"
        if status == "ALERT":
            alerts += 1
        print(f"{status:5s}  tags={tags}  reqs={count}  tokens={tokens}  total=${cost:.6f}  per_req=${per_req:.6f}")

    print("\n== Spend by user (today UTC, illustrative USD) ==")
    for user in USERS_TO_CHECK:
        user_query = {
            "view": "observations",
            "metrics": [
                {"measure": "count", "aggregation": "count"},
                {"measure": "totalCost", "aggregation": "sum"},
            ],
            "filters": [
                {"column": "type", "operator": "=", "value": "GENERATION", "type": "string"},
                {"column": "userId", "operator": "=", "value": user, "type": "string"},
            ],
            "fromTimestamp": start_of_day.isoformat().replace("+00:00", "Z"),
            "toTimestamp": end_of_day.isoformat().replace("+00:00", "Z"),
        }
        rows = query_metrics(base_url, auth_header, user_query)
        count = int(rows[0].get("count_count") or 0) if rows else 0
        cost = float(rows[0].get("sum_totalCost") or 0.0) if rows else 0.0
        status = "ALERT" if cost > DAILY_USER_BUDGET_USD else "OK"
        if status == "ALERT":
            alerts += 1
        print(f"{status:5s}  user={user:6s}  reqs={count}  total=${cost:.6f}  budget=${DAILY_USER_BUDGET_USD:.4f}")

    return 1 if alerts else 0


if __name__ == "__main__":
    raise SystemExit(main())
