#!/usr/bin/env python3
"""Simple concurrent load tester for an OpenAI-compatible streaming LLM endpoint."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import sys
import time
import urllib.error
import urllib.request


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(idx, len(ordered) - 1))
    return ordered[idx]


def check_health(base_url: str, timeout: float) -> bool:
    url = f"{base_url.rstrip('/')}/health"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def send_one(
    endpoint: str,
    model: str,
    prompt: str,
    max_tokens: int,
    timeout: float,
) -> dict:
    payload = {
        "model": model,
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    start = time.perf_counter()
    ttft: float | None = None
    tokens: int | None = None
    chunks = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return {
                    "ok": False,
                    "error": f"HTTP {resp.status}",
                    "ttft": None,
                    "total": time.perf_counter() - start,
                    "tokens": 0,
                }
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data: "):
                    continue
                body = line[6:]
                if body == "[DONE]":
                    break
                try:
                    event = json.loads(body)
                except json.JSONDecodeError:
                    continue

                timings = event.get("timings")
                if isinstance(timings, dict) and timings.get("predicted_n") is not None:
                    tokens = int(timings["predicted_n"])

                usage = event.get("usage")
                if isinstance(usage, dict) and usage.get("completion_tokens") is not None:
                    tokens = int(usage["completion_tokens"])

                choices = event.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        if ttft is None:
                            ttft = time.perf_counter() - start
                        chunks += 1

        total = time.perf_counter() - start
        if ttft is None:
            ttft = total
        return {
            "ok": True,
            "error": None,
            "ttft": ttft,
            "total": total,
            "tokens": tokens if tokens is not None else chunks,
        }
    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "error": f"HTTP {exc.code}",
            "ttft": None,
            "total": time.perf_counter() - start,
            "tokens": 0,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": type(exc).__name__,
            "ttft": None,
            "total": time.perf_counter() - start,
            "tokens": 0,
        }


def run_level(
    endpoint: str,
    model: str,
    prompt: str,
    max_tokens: int,
    timeout: float,
    users: int,
    total_requests: int,
) -> dict:
    wall_start = time.perf_counter()
    results: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=users) as pool:
        futures = [
            pool.submit(send_one, endpoint, model, prompt, max_tokens, timeout)
            for _ in range(total_requests)
        ]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    wall_s = time.perf_counter() - wall_start

    ok_results = [r for r in results if r["ok"]]
    err_count = len(results) - len(ok_results)
    ttfts = [r["ttft"] for r in ok_results]
    totals = [r["total"] for r in ok_results]
    total_tokens = sum(r["tokens"] for r in ok_results)
    tok_per_s = (total_tokens / wall_s) if wall_s > 0 else 0.0
    req_per_min = (len(ok_results) / wall_s) * 60.0 if wall_s > 0 else 0.0

    return {
        "users": users,
        "requests": total_requests,
        "ok": len(ok_results),
        "errors": err_count,
        "ttft_p50": percentile(ttfts, 50),
        "total_p50": percentile(totals, 50),
        "total_p95": percentile(totals, 95),
        "tok_s": tok_per_s,
        "req_min": req_per_min,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Load test an OpenAI-compatible streaming LLM endpoint."
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8080",
        help="Base URL of the model server (default: http://127.0.0.1:8080)",
    )
    parser.add_argument(
        "--users",
        default="1,2,4",
        help="Comma-separated concurrent user counts (default: 1,2,4)",
    )
    parser.add_argument(
        "--requests",
        type=int,
        default=0,
        help="Requests per level (default: max(users * 2, 4))",
    )
    parser.add_argument(
        "--model",
        default="qwen2.5-0.5b-instruct",
        help="Model name sent in the JSON payload",
    )
    parser.add_argument(
        "--prompt",
        default="Explain Kubernetes readiness probes in two short sentences.",
        help="Prompt sent to /v1/chat/completions",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=64,
        help="Maximum completion tokens per request (default: 64)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="Per-request timeout in seconds (default: 60)",
    )
    args = parser.parse_args()

    try:
        user_levels = [int(x.strip()) for x in args.users.split(",") if x.strip()]
    except ValueError:
        print("ERROR: --users must be a comma-separated list of integers.", file=sys.stderr)
        return 1

    if not user_levels or any(u < 1 for u in user_levels):
        print("ERROR: every value in --users must be at least 1.", file=sys.stderr)
        return 1

    if not check_health(args.url, timeout=5.0):
        print(f"ERROR: Cannot reach {args.url.rstrip('/')}/health.", file=sys.stderr)
        print("Start the port-forward in another terminal first:", file=sys.stderr)
        print("  kubectl port-forward --address 127.0.0.1 svc/llm 8080:8080", file=sys.stderr)
        return 1

    endpoint = f"{args.url.rstrip('/')}/v1/chat/completions"
    print(f"Target: {endpoint} (model={args.model}, max_tokens={args.max_tokens})")
    print(
        f"{'Users':>5}  {'OK/Total':>8}  {'Err':>3}  "
        f"{'TTFT p50':>9}  {'Total p50':>9}  {'Total p95':>9}  "
        f"{'Tok/s':>7}  {'Req/min':>7}"
    )
    print("-" * 72)

    for users in user_levels:
        req_count = args.requests if args.requests > 0 else max(users * 2, 4)
        row = run_level(
            endpoint=endpoint,
            model=args.model,
            prompt=args.prompt,
            max_tokens=args.max_tokens,
            timeout=args.timeout,
            users=users,
            total_requests=req_count,
        )
        print(
            f"{row['users']:>5}  {row['ok']:>3}/{row['requests']:<4}  {row['errors']:>3}  "
            f"{row['ttft_p50']:>8.2f}s  {row['total_p50']:>8.2f}s  {row['total_p95']:>8.2f}s  "
            f"{row['tok_s']:>7.1f}  {row['req_min']:>7.1f}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
