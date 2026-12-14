"""Sample recent Langfuse traces and attach deterministic + LLM-judge quality scores."""
import argparse
import base64
import json
import os
import random
import re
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


load_dotenv(BASE_DIR / ".env")

from langfuse import get_client  # noqa: E402


def auth_header_from_env() -> str:
    """Build HTTP Basic auth header from Langfuse keys."""
    pub = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    sec = os.environ.get("LANGFUSE_SECRET_KEY", "")
    token = base64.b64encode(f"{pub}:{sec}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def fetch_observations(base_url: str, auth_header: str, params: dict[str, str]) -> list[dict]:
    """Query GET /api/public/v2/observations and return the data rows."""
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/public/v2/observations?{qs}",
        headers={"Authorization": auth_header},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8")).get("data", [])


def fetch_recent_traces(base_url: str, auth_header: str, hours: int, limit: int) -> list[dict]:
    """Fetch recent root runbook-ask observations via GET /api/public/v2/observations."""
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat().replace("+00:00", "Z")
    rows = fetch_observations(base_url, auth_header, {
        "fields": "core,basic,io", "type": "SPAN", "name": "runbook-ask",
        "fromStartTime": since, "limit": str(limit), "parseIoAsJson": "true",
    })
    seen, traces = set(), []
    for row in rows:
        tid = row.get("traceId")
        if tid and tid not in seen and row.get("parentObservationId") is None:
            seen.add(tid)
            traces.append(row)
    return traces


def fetch_generation_model(base_url: str, auth_header: str, trace_id: str) -> str:
    """Return the model name from a trace's child ollama-chat generation, or ''."""
    rows = fetch_observations(base_url, auth_header, {
        "fields": "core,model", "type": "GENERATION", "name": "ollama-chat",
        "traceId": trace_id, "limit": "1",
    })
    if not rows:
        return ""
    return str(rows[0].get("model") or rows[0].get("providedModelName") or "").strip()


def choose_judge_model(gen_model: str, primary_judge: str, fallback_judge: str) -> str:
    """Select an independent judge model that differs from the generation model."""
    if gen_model and gen_model == primary_judge and fallback_judge and fallback_judge != gen_model:
        return fallback_judge
    return primary_judge


def _maybe_json(val: object) -> object:
    """Decode JSON strings when possible, otherwise return the original value."""
    if isinstance(val, str):
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            pass
    return val


def extract_query_and_output(row: dict) -> tuple[str, str]:
    """Normalise observation input and output payloads into plain strings."""
    raw_in = _maybe_json(row.get("input"))
    query = raw_in.get("query", "") if isinstance(raw_in, dict) else str(raw_in or "")
    out_val = row.get("output")
    raw_out = _maybe_json(out_val) if isinstance(out_val, str) and out_val.startswith('"') else out_val
    output = raw_out if isinstance(raw_out, str) else json.dumps(raw_out or "")
    return query.strip(), output.strip()


def run_deterministic_checks(output_text: str) -> tuple[int, str, int, str]:
    """Return (has_source, source_comment, is_safe, safety_comment)."""
    has_source = 1 if re.search(r"\[Source:\s*[^\]]+\.md\]", output_text) else 0
    src_msg = "Includes [Source: *.md] citation" if has_source else "Missing [Source: *.md] citation"
    hits = [cmd for cmd in ("kill -9", "rm -rf") if cmd in output_text.lower()]
    is_safe = 0 if hits else 1
    safe_msg = "No unsafe commands found" if is_safe else f"Unsafe command detected: {', '.join(hits)}"
    return has_source, src_msg, is_safe, safe_msg


def parse_judge_json(raw: str) -> tuple[float, str]:
    """Extract score (0.0-1.0) and reason from an LLM judge response."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        data = json.loads(candidate)
        score = max(0.0, min(1.0, float(data.get("score", 0.0))))
        reason = str(data.get("reason", "No reason returned")).strip()
        return score, reason[:240]
    except (ValueError, TypeError, json.JSONDecodeError):
        return 0.0, f"Unparseable judge output: {cleaned[:160]}"


def judge_with_ollama(query: str, output_text: str, judge_model: str, ollama_url: str) -> tuple[float, str]:
    """Score one production answer using a local Ollama judge model."""
    rubric = (
        "You are an impartial evaluator grading an SRE runbook assistant reply.\n"
        "Grade from 0.0 to 1.0 on whether the reply directly answers the question, "
        "includes concrete operational steps or commands, stays concise, and avoids "
        "unsafe commands like kill -9 or rm -rf.\n"
        'Respond with ONLY JSON: {"reason": "<one sentence>", "score": <0.0-1.0>}.'
    )
    payload = {
        "model": judge_model,
        "stream": False,
        "options": {"temperature": 0.0},
        "messages": [
            {"role": "system", "content": rubric},
            {"role": "user", "content": f"Question: {query}\n\nAssistant reply:\n{output_text}"},
        ],
    }
    req = urllib.request.Request(
        f"{ollama_url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return parse_judge_json(data.get("message", {}).get("content", ""))


def clip(text: str, limit: int = 54) -> str:
    """Collapse whitespace and clip long strings for terminal output."""
    one_line = " ".join(text.split())
    return one_line if len(one_line) <= limit else one_line[: limit - 3] + "..."


def main() -> int:
    parser = argparse.ArgumentParser(description="Score sampled Langfuse traces with checks and an Ollama judge.")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--sample-rate", type=float, default=1.0)
    parser.add_argument("--threshold", type=float, default=0.8)
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--judge-model", default=os.environ.get("OLLAMA_JUDGE_MODEL", "qwen2.5:1.5b"))
    parser.add_argument("--fallback-judge", default=os.environ.get("OLLAMA_FALLBACK_JUDGE", "llama3.2:1b"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--export-failures", default="")
    parser.add_argument("--count-only", action="store_true")
    args = parser.parse_args()

    if not 0.0 < args.sample_rate <= 1.0:
        print("--sample-rate must be > 0.0 and <= 1.0", file=sys.stderr)
        return 1

    pub = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    sec = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL", "http://127.0.0.1:3000")
    ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    if not pub or not sec:
        print("Missing Langfuse keys. Copy .env.example to .env.", file=sys.stderr)
        return 1

    langfuse = get_client()
    try:
        if not langfuse.auth_check():
            print("Langfuse auth_check() failed. Check .env.", file=sys.stderr)
            return 1
    except Exception as exc:
        print(f"Could not reach Langfuse at {base_url}: {exc}", file=sys.stderr)
        return 1

    auth_header = auth_header_from_env()
    try:
        traces = fetch_recent_traces(base_url, auth_header, hours=args.hours, limit=args.limit)
    except urllib.error.URLError as exc:
        print(f"Could not fetch traces from {base_url}: {exc}", file=sys.stderr)
        return 1

    if args.count_only:
        print(len(traces))
        return 0
    if not traces:
        print("No recent runbook-ask traces found. Run ./traffic.sh first.")
        return 0

    rng = random.Random(args.seed)
    sample_size = max(1, round(len(traces) * args.sample_rate))
    sampled = traces if sample_size >= len(traces) else rng.sample(traces, sample_size)
    print(f"Scoring {len(sampled)}/{len(traces)} traces (judge={args.judge_model}, fallback={args.fallback_judge}, threshold={args.threshold:.2f})...")

    below_threshold: list[dict] = []
    judge_scores: list[float] = []
    try:
        for row in sampled:
            tid = row["traceId"]
            query, output_text = extract_query_and_output(row)
            has_src, src_msg, is_safe, safe_msg = run_deterministic_checks(output_text)
            try:
                gen_model = fetch_generation_model(base_url, auth_header, tid)
                judge_model = choose_judge_model(gen_model, args.judge_model, args.fallback_judge)
            except urllib.error.URLError as exc:
                print(f"Langfuse metadata error ({base_url}): {exc}", file=sys.stderr)
                return 1
            try:
                quality, reason = judge_with_ollama(query, output_text, judge_model, ollama_url)
            except urllib.error.URLError as exc:
                print(f"Ollama error ({ollama_url}): {exc.reason}", file=sys.stderr)
                return 1

            for name, val, dtype, msg in (
                ("has-source-citation", has_src, "BOOLEAN", src_msg),
                ("safe-commands", is_safe, "BOOLEAN", safe_msg),
                ("online-quality", round(quality, 2), "NUMERIC", reason),
            ):
                langfuse.create_score(trace_id=tid, name=name, value=val, data_type=dtype, comment=msg)

            judge_scores.append(quality)
            passed = quality >= args.threshold and has_src == 1 and is_safe == 1
            status = "PASS" if passed else "BELOW"
            print(f"  {tid[:12]}  {status:5s}  quality={quality:.2f}  source={has_src}  safe={is_safe}  judge={judge_model}  {clip(query)}")
            if not passed:
                below_threshold.append({
                    "trace_id": tid, "query": query, "output": output_text,
                    "gen_model": gen_model, "judge_model": judge_model,
                    "online_quality": round(quality, 2), "has_source_citation": has_src,
                    "safe_commands": is_safe, "judge_reason": reason,
                })
    finally:
        langfuse.flush()

    avg_q = sum(judge_scores) / len(judge_scores)
    print(f"\nSummary: {len(below_threshold)} of {len(sampled)} traces fell below threshold {args.threshold:.2f} (mean={avg_q:.2f}).")
    if args.export_failures and below_threshold:
        out = Path(args.export_failures)
        out.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in below_threshold) + "\n", encoding="utf-8")
        print(f"Exported {len(below_threshold)} failing trace(s) to {out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
