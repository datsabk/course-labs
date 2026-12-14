"""Small local RAG runbook bot used by promptfoo in 03-rag-evals."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

RUNBOOKS_DIR = Path(__file__).resolve().parent / "runbooks"
DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = "llama3.2:1b"

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "in", "is", "it", "of", "on", "or", "should", "the",
    "to", "we", "what", "when", "why", "with",
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_-]+", text.lower()) if t not in STOPWORDS}


def retrieve(query: str, top_k: int = 1) -> list[dict[str, str]]:
    """Return top_k runbook files ranked by non-stopword keyword overlap."""
    q_tokens = _tokens(query)
    scored: list[tuple[int, str, str]] = []
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        body = path.read_text(encoding="utf-8").strip()
        overlap = len(q_tokens & _tokens(body))
        scored.append((overlap, path.name, body))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [{"source": name, "text": body} for _, name, body in scored[:top_k]]


def ask_bot(query: str, model: str = DEFAULT_MODEL, base_url: str = DEFAULT_BASE_URL, top_k: int = 1) -> dict:
    """Retrieve matching runbooks and generate a grounded answer via Ollama."""
    docs = retrieve(query, top_k=top_k)
    context_text = "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)
    system_prompt = (
        "You are an SRE runbook assistant. Answer the question using ONLY the runbook excerpt below. "
        "Quote exact commands and numbers from the excerpt. Keep your answer to two or three sentences. "
        "If the excerpt does not cover the question, state that the retrieved runbook does not answer it."
    )
    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.0},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Runbook excerpt:\n{context_text}\n\nQuestion: {query}"},
        ],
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
    return {
        "answer": answer,
        "context": context_text,
        "sources": [doc["source"] for doc in docs],
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }


def call_api(prompt: str, options: dict, context: dict) -> dict:
    """Promptfoo Python provider entrypoint."""
    cfg = options.get("config", {})
    model = cfg.get("model", DEFAULT_MODEL)
    base_url = cfg.get("baseUrl", DEFAULT_BASE_URL)
    top_k = int(cfg.get("topK", 1))
    query = context.get("vars", {}).get("query", prompt)
    try:
        res = ask_bot(query=query, model=model, base_url=base_url, top_k=top_k)
    except urllib.error.URLError as exc:
        return {"error": f"Could not reach Ollama at {base_url}: {exc.reason}"}
    return {
        "output": res["answer"],
        "metadata": {
            "context": res["context"],
            "sources": res["sources"],
        },
        "tokenUsage": {
            "prompt": res["prompt_tokens"],
            "completion": res["completion_tokens"],
            "total": res["prompt_tokens"] + res["completion_tokens"],
        },
    }


if __name__ == "__main__":
    user_query = " ".join(sys.argv[1:]).strip() or "How do I safely drain and restart payment-worker?"
    result = ask_bot(user_query)
    print(f"Sources: {', '.join(result['sources'])}")
    print(f"Answer:  {result['answer']}")
