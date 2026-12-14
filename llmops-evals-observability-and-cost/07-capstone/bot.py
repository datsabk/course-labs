"""Local runbook bot for the end-to-end LLMOps capstone pipeline."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RUNBOOKS_DIR = BASE_DIR / "runbooks"
SYSTEM_PROMPT_PATH = BASE_DIR / "prompts" / "system.txt"

DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = "llama3.2:1b"

# Illustrative per-token USD rates matching lesson 12 (04-langfuse/set_prices.py)
MODEL_RATES = {
    "llama3.2:1b": (0.0000002, 0.0000008),   # $0.20 in / $0.80 out per 1M tokens
    "qwen2.5:1.5b": (0.0000010, 0.0000040),  # $1.00 in / $4.00 out per 1M tokens
}

STOPWORDS = set(
    "a an and are as at be by can do for from how i in is it of on or should the to we what when why with".split()
)


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_-]+", text.lower()) if t not in STOPWORDS}


def normalise_query(query: str) -> str:
    """Collapse extra whitespace and strip leading/trailing space."""
    return re.sub(r"\s+", " ", query.strip())


def load_system_prompt(path: Path = SYSTEM_PROMPT_PATH) -> str:
    """Read a system prompt file and reject empty prompts."""
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"System prompt file is empty: {path}")
    return text


def retrieve_runbooks(query: str, top_k: int = 1) -> list[dict[str, str]]:
    """Return top_k runbooks ranked by non-stopword keyword overlap."""
    q_tokens = _tokens(query)
    scored: list[tuple[int, str, str]] = []
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        body = path.read_text(encoding="utf-8").strip()
        overlap = len(q_tokens & _tokens(body))
        scored.append((overlap, path.name, body))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [{"source": name, "text": body} for _, name, body in scored[:top_k]]


def compute_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Compute illustrative USD cost for local models using lesson 12 rates."""
    in_rate, out_rate = MODEL_RATES.get(model, (0.0000010, 0.0000040))
    return (prompt_tokens * in_rate) + (completion_tokens * out_rate)


def call_ollama(
    messages: list[dict[str, str]],
    model: str,
    base_url: str,
    num_predict: int = 90,
) -> tuple[str, int, int]:
    """Call Ollama /api/chat and return (content, prompt_tokens, completion_tokens)."""
    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": int(num_predict)},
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


def ask_bot(
    query: str,
    model: str = DEFAULT_MODEL,
    top_k: int = 1,
    num_predict: int = 90,
    prompt_path: Path = SYSTEM_PROMPT_PATH,
    base_url: str = DEFAULT_BASE_URL,
) -> dict:
    """Answer an SRE runbook question using the selected prompt file."""
    start = time.perf_counter()
    cleaned = normalise_query(query)
    system_prompt = load_system_prompt(prompt_path)
    docs = retrieve_runbooks(cleaned, top_k=top_k)
    sources = [doc["source"] for doc in docs]
    context_text = "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Excerpt:\n{context_text}\n\nQuestion: {cleaned}"},
    ]
    answer, prompt_tokens, completion_tokens = call_ollama(
        messages=messages,
        model=model,
        base_url=base_url,
        num_predict=num_predict,
    )
    elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
    cost = compute_cost(model, prompt_tokens, completion_tokens)
    return {
        "answer": answer,
        "sources": sources,
        "context_text": context_text,
        "messages": messages,
        "model": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cost": cost,
        "latency_ms": elapsed_ms,
    }


def call_api(prompt: str, options: dict, context: dict) -> dict:
    """Promptfoo Python provider entrypoint."""
    cfg = options.get("config", {})
    query = context.get("vars", {}).get("query", prompt)
    model = cfg.get("model", DEFAULT_MODEL)
    top_k = int(cfg.get("topK", 1))
    num_predict = int(cfg.get("numPredict", 90))
    prompt_file = cfg.get("promptFile")
    prompt_path = (BASE_DIR / prompt_file) if prompt_file else SYSTEM_PROMPT_PATH
    base_url = os.environ.get("OLLAMA_BASE_URL") or cfg.get("baseUrl") or DEFAULT_BASE_URL

    try:
        res = ask_bot(
            query=query,
            model=model,
            top_k=top_k,
            num_predict=num_predict,
            prompt_path=prompt_path,
            base_url=base_url,
        )
    except urllib.error.URLError as exc:
        return {"error": f"Could not reach Ollama at {base_url}: {exc.reason}"}

    total_tokens = res["prompt_tokens"] + res["completion_tokens"]
    return {
        "output": res["answer"],
        "cost": res["cost"],
        "tokenUsage": {
            "prompt": res["prompt_tokens"],
            "completion": res["completion_tokens"],
            "total": total_tokens,
        },
        "metadata": {
            "model": res["model"],
            "sources": res["sources"],
            "latency_ms": res["latency_ms"],
        },
    }
