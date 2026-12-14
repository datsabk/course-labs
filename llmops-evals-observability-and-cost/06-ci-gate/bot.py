"""Local runbook bot for the CI quality gate lab."""
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RUNBOOKS_DIR = BASE_DIR / "runbooks"
SYSTEM_PROMPT_PATH = BASE_DIR / "prompts" / "system.txt"

DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = "llama3.2:1b"

STOPWORDS = set(
    "a an and are as at be by can do for from how i in is it of on or should the to we what when why with".split()
)


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_-]+", text.lower()) if t not in STOPWORDS}


def normalise_query(query: str) -> str:
    """Collapse extra whitespace and strip leading/trailing space."""
    return re.sub(r"\s+", " ", query.strip())


def load_system_prompt(path: Path = SYSTEM_PROMPT_PATH) -> str:
    """Read the active system prompt from prompts/system.txt."""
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


def call_ollama(messages: list[dict[str, str]], model: str, base_url: str, num_predict: int = 90) -> str:
    """Call Ollama /api/chat and return the assistant reply text."""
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
    return data.get("message", {}).get("content", "").strip()


def ask_bot(
    query: str,
    model: str = DEFAULT_MODEL,
    top_k: int = 1,
    num_predict: int = 90,
    base_url: str = DEFAULT_BASE_URL,
) -> dict:
    """Answer an SRE runbook question using the active prompts/system.txt."""
    cleaned = normalise_query(query)
    system_prompt = load_system_prompt()
    docs = retrieve_runbooks(cleaned, top_k=top_k)
    context_text = "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Excerpt:\n{context_text}\n\nQuestion: {cleaned}"},
    ]
    answer = call_ollama(messages=messages, model=model, base_url=base_url, num_predict=num_predict)
    return {"answer": answer, "sources": [doc["source"] for doc in docs], "model": model}


def call_api(prompt: str, options: dict, context: dict) -> dict:
    """Promptfoo Python provider entrypoint."""
    cfg = options.get("config", {})
    query = context.get("vars", {}).get("query", prompt)
    model = cfg.get("model", DEFAULT_MODEL)
    top_k = int(cfg.get("topK", 1))
    num_predict = int(cfg.get("numPredict", 90))
    base_url = os.environ.get("OLLAMA_BASE_URL") or cfg.get("baseUrl") or DEFAULT_BASE_URL

    try:
        res = ask_bot(query=query, model=model, top_k=top_k, num_predict=num_predict, base_url=base_url)
    except urllib.error.URLError as exc:
        return {"error": f"Could not reach Ollama at {base_url}: {exc.reason}"}

    return {"output": res["answer"], "metadata": {"model": res["model"], "sources": res["sources"]}}
