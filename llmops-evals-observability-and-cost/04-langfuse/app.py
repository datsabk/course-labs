"""Local RAG runbook assistant instrumented with the Langfuse Python SDK."""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RUNBOOKS_DIR = BASE_DIR / "runbooks"

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "in", "is", "it", "of", "on", "or", "should", "the",
    "to", "we", "what", "when", "why", "with",
}


def load_dotenv(env_path: Path) -> None:
    """Populate unset environment variables from a local .env file."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


load_dotenv(BASE_DIR / ".env")

from langfuse import get_client, propagate_attributes  # noqa: E402

DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:1b")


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


def call_ollama(messages: list[dict[str, str]], model: str, base_url: str) -> tuple[str, int, int]:
    """Send a chat request to Ollama and return (content, prompt_tokens, completion_tokens)."""
    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.0},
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


def format_response(raw_answer: str, sources: list[str]) -> str:
    """Normalise whitespace and append the cited runbook filename."""
    cleaned = re.sub(r"\s+", " ", raw_answer).strip()
    source_label = ", ".join(sources) if sources else "none"
    return f"{cleaned}\n[Source: {source_label}]"


def ask_bot(
    query: str,
    model: str,
    base_url: str,
    top_k: int = 1,
    feature: str = "runbook-qa",
    user_id: str = "dev-user",
    environment: str = "dev",
) -> dict:
    """Run retrieval, generation, and formatting inside one tagged Langfuse trace."""
    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = environment
    langfuse = get_client()

    with langfuse.start_as_current_observation(
        as_type="span",
        name="runbook-ask",
        input={"query": query, "feature": feature},
    ) as root:
        trace_id = root.trace_id

        with propagate_attributes(
            user_id=user_id,
            tags=[f"feature:{feature}"],
            metadata={"feature": feature},
        ):
            with langfuse.start_as_current_observation(
                as_type="span",
                name="retrieve-runbooks",
                input={"query": query, "top_k": top_k},
            ) as retrieval_span:
                docs = retrieve_runbooks(query, top_k=top_k)
                sources = [doc["source"] for doc in docs]
                context_text = "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)
                retrieval_span.update(output={"sources": sources, "context": context_text})

            system_prompt = (
                "You are an SRE runbook assistant. Answer the question using ONLY the runbook excerpt below. "
                "Quote exact commands and numbers from the excerpt. Keep your answer to two or three sentences. "
                "If the excerpt does not cover the question, state that the retrieved runbook does not answer it."
            )
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Runbook excerpt:\n{context_text}\n\nQuestion: {query}"},
            ]

            with langfuse.start_as_current_observation(
                as_type="generation",
                name="ollama-chat",
                model=model,
                input=messages,
            ) as generation:
                raw_answer, prompt_tokens, completion_tokens = call_ollama(
                    messages=messages,
                    model=model,
                    base_url=base_url,
                )
                generation.update(
                    output=raw_answer,
                    model_parameters={"temperature": 0.0},
                    usage_details={
                        "input": prompt_tokens,
                        "output": completion_tokens,
                    },
                )

            with langfuse.start_as_current_observation(
                as_type="span",
                name="format-response",
                input={"raw_answer": raw_answer, "sources": sources},
            ) as format_span:
                formatted = format_response(raw_answer, sources)
                format_span.update(output=formatted)

            root.update(output=formatted)

    return {
        "trace_id": trace_id,
        "model": model,
        "feature": feature,
        "user_id": user_id,
        "environment": environment,
        "sources": sources,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "answer": formatted,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask the traced runbook bot a question.")
    parser.add_argument(
        "--ask",
        default="How do I restart the payments service?",
        help="Question for the runbook bot",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Ollama model tag")
    parser.add_argument("--top-k", type=int, default=1, help="Number of runbooks to retrieve")
    parser.add_argument("--feature", default="runbook-qa", help="Feature tag (for example triage, summary, postmortem)")
    parser.add_argument("--user", default="dev-user", help="User ID for per-user cost tracking")
    parser.add_argument(
        "--env",
        default=os.environ.get("LANGFUSE_TRACING_ENVIRONMENT", "dev"),
        help="Deployment environment (for example dev, staging, prod)",
    )
    args = parser.parse_args()

    if not os.environ.get("LANGFUSE_PUBLIC_KEY") or not os.environ.get("LANGFUSE_SECRET_KEY"):
        print(
            "Missing LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY. "
            "Copy .env.example to .env first.",
            file=sys.stderr,
        )
        return 1

    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = args.env
    langfuse = get_client()
    try:
        if not langfuse.auth_check():
            print(
                "Langfuse auth_check() failed. Verify keys and LANGFUSE_BASE_URL in .env.",
                file=sys.stderr,
            )
            return 1
    except Exception as exc:
        print(
            f"Could not reach Langfuse at {os.environ.get('LANGFUSE_BASE_URL', 'http://127.0.0.1:3000')}: {exc}",
            file=sys.stderr,
        )
        return 1

    try:
        result = ask_bot(
            query=args.ask,
            model=args.model,
            base_url=DEFAULT_OLLAMA_URL,
            top_k=args.top_k,
            feature=args.feature,
            user_id=args.user,
            environment=args.env,
        )
    except urllib.error.URLError as exc:
        print(f"Could not reach Ollama at {DEFAULT_OLLAMA_URL}: {exc.reason}", file=sys.stderr)
        return 1
    finally:
        langfuse.flush()

    total_tokens = result["prompt_tokens"] + result["completion_tokens"]
    print(f"Trace ID: {result['trace_id']}")
    print(f"Model:    {result['model']}")
    print(f"Tags:     feature:{result['feature']} | user={result['user_id']} | env={result['environment']}")
    print(f"Sources:  {', '.join(result['sources'])}")
    print(f"Tokens:   {result['prompt_tokens']} in, {result['completion_tokens']} out ({total_tokens} total)")
    print(f"Answer:   {result['answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
