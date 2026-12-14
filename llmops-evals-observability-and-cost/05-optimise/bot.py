"""Local runbook assistant demonstrating caching, prompt/output trimming, and model routing."""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RUNBOOKS_DIR = BASE_DIR / "runbooks"
CACHE_DIR = BASE_DIR / ".cache"

DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
SMALL_MODEL = "llama3.2:1b"
LARGE_MODEL = "qwen2.5:1.5b"

# Illustrative per-token USD rates matching lesson 12 (04-langfuse/set_prices.py)
MODEL_RATES = {
    "llama3.2:1b": (0.0000002, 0.0000008),   # $0.20 in / $0.80 out per 1M tokens
    "qwen2.5:1.5b": (0.0000010, 0.0000040),  # $1.00 in / $4.00 out per 1M tokens
}

STOPWORDS = set("a an and are as at be by can do for from how i in is it of on or should the to we what when why with".split())

HARD_KEYWORDS = {"why", "explain", "compare", "difference", "and", "both", "root"}

VERBOSE_PROMPT = (
    "You are an experienced Site Reliability Engineering (SRE) runbook assistant helping engineers "
    "resolve production incidents safely and thoroughly. Read every provided runbook excerpt carefully "
    "before answering. Always ground your explanation strictly in the provided excerpts, quote exact "
    "commands, file paths, configuration keys, and numeric limits verbatim, and explain any operational "
    "warnings mentioned in the runbook. If the excerpts do not contain the answer, state that clearly."
)

CONCISE_PROMPT = (
    "Answer in at most two sentences using only the excerpt below. "
    "Keep exact commands, config keys, and warnings verbatim."
)


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_-]+", text.lower()) if t not in STOPWORDS}


def retrieve_runbooks(query: str, top_k: int = 1) -> list[dict[str, str]]:
    """Return top_k runbook files ranked by non-stopword keyword overlap."""
    q_tokens = _tokens(query)
    scored: list[tuple[int, str, str]] = []
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        body = path.read_text(encoding="utf-8").strip()
        overlap = len(q_tokens & _tokens(body))
        scored.append((overlap, path.name, body))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [{"source": name, "text": body} for _, name, body in scored[:top_k]]


def runbooks_fingerprint() -> str:
    """Hash runbook contents so any runbook edit invalidates stale cache entries."""
    h = hashlib.sha256()
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()[:12]


def normalise_query(query: str) -> str:
    """Collapse whitespace, lowercase, and trim trailing sentence punctuation."""
    cleaned = re.sub(r"\s+", " ", query.strip().lower())
    return cleaned.rstrip("?!.")


def is_hard_query(query: str) -> bool:
    """Classify a query as hard if it is long or asks multi-part / causal questions."""
    words = re.findall(r"[a-z0-9_-]+", query.lower())
    if len(words) >= 12:
        return True
    return any(word in HARD_KEYWORDS for word in words)


def select_model(query: str, route_enabled: bool, small_model: str, large_model: str) -> tuple[str, str]:
    """Choose small or large model based on query difficulty when routing is enabled."""
    if not route_enabled:
        return large_model, "fixed-large"
    if is_hard_query(query):
        return large_model, "routed-hard"
    return small_model, "routed-easy"


def build_cache_key(
    query: str, prompt_style: str, system_prompt: str,
    top_k: int, num_predict: int | None, model: str,
) -> str:
    """Build a cache key covering normalised query, prompt, config, and runbook fingerprint."""
    payload = {
        "q": normalise_query(query),
        "prompt_style": prompt_style,
        "prompt": hashlib.sha256(system_prompt.encode()).hexdigest()[:12],
        "top_k": top_k,
        "num_predict": num_predict,
        "model": model,
        "runbooks": runbooks_fingerprint(),
    }
    raw = json.dumps(payload, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()


def read_cache(key: str, ttl_seconds: int) -> dict | None:
    """Return cached entry if present and within TTL, else None."""
    path = CACHE_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if time.time() - float(entry.get("ts", 0)) > ttl_seconds:
        return None
    return entry


def write_cache(key: str, entry: dict) -> None:
    """Persist a response entry to the local file cache."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{key}.json"
    path.write_text(json.dumps(entry), encoding="utf-8")


def call_ollama(
    messages: list[dict[str, str]],
    model: str,
    base_url: str,
    num_predict: int | None = None,
) -> tuple[str, int, int]:
    """Call Ollama /api/chat and return (content, prompt_tokens, completion_tokens)."""
    chat_options: dict[str, object] = {"temperature": 0.0}
    if num_predict is not None:
        chat_options["num_predict"] = int(num_predict)

    payload = {
        "model": model,
        "stream": False,
        "options": chat_options,
        "messages": messages,
    }
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    answer = data.get("message", {}).get("content", "").strip()
    prompt_tokens = int(data.get("prompt_eval_count", 0))
    completion_tokens = int(data.get("eval_count", 0))
    return answer, prompt_tokens, completion_tokens


def compute_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Compute illustrative USD cost for local models using lesson 12 rates."""
    in_rate, out_rate = MODEL_RATES.get(model, (0.0000010, 0.0000040))
    return (prompt_tokens * in_rate) + (completion_tokens * out_rate)


def ask_bot(
    query: str,
    cache_enabled: bool = False,
    ttl_seconds: int = 3600,
    prompt_style: str = "verbose",
    top_k: int = 2,
    num_predict: int | None = None,
    route_enabled: bool = False,
    small_model: str = SMALL_MODEL,
    large_model: str = LARGE_MODEL,
    base_url: str = DEFAULT_BASE_URL,
) -> dict:
    """Answer a runbook query with optional cache, prompt/output limits, and routing."""
    start = time.perf_counter()
    model, route_tier = select_model(query, route_enabled, small_model, large_model)
    system_prompt = CONCISE_PROMPT if prompt_style == "concise" else VERBOSE_PROMPT
    key = build_cache_key(query, prompt_style, system_prompt, top_k, num_predict, model)

    if cache_enabled:
        cached_entry = read_cache(key, ttl_seconds)
        if cached_entry is not None:
            elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
            return {
                "answer": cached_entry["answer"],
                "model": model,
                "route": route_tier,
                "cache_hit": True,
                "sources": cached_entry.get("sources", []),
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost": 0.0,
                "latency_ms": elapsed_ms,
            }

    docs = retrieve_runbooks(query, top_k=top_k)
    sources = [doc["source"] for doc in docs]
    context_text = "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Excerpt:\n{context_text}\n\nQuestion: {query}"},
    ]

    answer, prompt_tokens, completion_tokens = call_ollama(
        messages=messages,
        model=model,
        base_url=base_url,
        num_predict=num_predict,
    )
    elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
    cost = compute_cost(model, prompt_tokens, completion_tokens)

    if cache_enabled:
        write_cache(key, {"answer": answer, "sources": sources, "model": model, "ts": time.time()})

    return {
        "answer": answer,
        "model": model,
        "route": route_tier,
        "cache_hit": False,
        "sources": sources,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cost": cost,
        "latency_ms": elapsed_ms,
    }


def call_api(prompt: str, options: dict, context: dict) -> dict:
    """Promptfoo Python provider entrypoint."""
    cfg = options.get("config", {})
    prompt_style = cfg.get("promptStyle", "verbose")
    top_k = int(cfg.get("topK", 2 if prompt_style == "verbose" else 1))
    raw_num_predict = cfg.get("numPredict")
    num_predict = int(raw_num_predict) if raw_num_predict is not None else None
    query = context.get("vars", {}).get("query", prompt)
    base_url = cfg.get("baseUrl", DEFAULT_BASE_URL)

    try:
        res = ask_bot(
            query=query,
            cache_enabled=bool(cfg.get("cache", False)),
            ttl_seconds=int(cfg.get("cacheTtlSeconds", 3600)),
            prompt_style=prompt_style,
            top_k=top_k,
            num_predict=num_predict,
            route_enabled=bool(cfg.get("route", False)),
            small_model=cfg.get("smallModel", SMALL_MODEL),
            large_model=cfg.get("largeModel", LARGE_MODEL),
            base_url=base_url,
        )
    except urllib.error.URLError as exc:
        return {"error": f"Could not reach Ollama at {base_url}: {exc.reason}"}

    total_tokens = res["prompt_tokens"] + res["completion_tokens"]
    return {
        "output": res["answer"],
        "cached": res["cache_hit"],
        "cost": res["cost"],
        "tokenUsage": {
            "prompt": res["prompt_tokens"],
            "completion": res["completion_tokens"],
            "total": total_tokens,
        },
        "metadata": {
            "model": res["model"],
            "route": res["route"],
            "cache_hit": res["cache_hit"],
            "sources": res["sources"],
            "latency_ms": res["latency_ms"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Test caching and routing on the local runbook bot.")
    parser.add_argument(
        "--mode",
        choices=["baseline", "cached", "routed"],
        default="routed",
        help="Optimisation mode (default: routed)",
    )
    parser.add_argument("query", nargs="*", help="Runbook question")
    args = parser.parse_args()
    query = " ".join(args.query).strip() or "How do I reload payment-worker?"

    presets = {
        "baseline": dict(cache=False, prompt_style="verbose", top_k=2, num_predict=None, route=False),
        "cached": dict(cache=True, prompt_style="concise", top_k=1, num_predict=100, route=False),
        "routed": dict(cache=True, prompt_style="concise", top_k=1, num_predict=100, route=True),
    }
    p = presets[args.mode]
    try:
        res = ask_bot(
            query=query,
            cache_enabled=p["cache"],
            prompt_style=p["prompt_style"],
            top_k=p["top_k"],
            num_predict=p["num_predict"],
            route_enabled=p["route"],
        )
    except urllib.error.URLError as exc:
        print(f"Could not reach Ollama at {DEFAULT_BASE_URL}: {exc.reason}", file=sys.stderr)
        return 1

    print(f"Mode:    {args.mode} | Model: {res['model']} ({res['route']}) | Cache hit: {res['cache_hit']}")
    print(f"Latency: {res['latency_ms']} ms | Tokens: {res['prompt_tokens']} in, {res['completion_tokens']} out")
    print(f"Cost:    ${res['cost']:.6f} (illustrative)")
    print(f"Answer:  {res['answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
