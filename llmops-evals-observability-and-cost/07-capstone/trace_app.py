"""Release and trace tagged runbook-bot requests in Langfuse with illustrative local pricing."""
import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import bot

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

from langfuse import get_client, propagate_attributes  # noqa: E402

ILLUSTRATIVE_MODELS = [
    {
        "modelName": "llama3.2:1b",
        "matchPattern": r"(?i)^llama3\.2:1b$",
        "unit": "TOKENS",
        "inputPrice": 0.0000002,   # $0.20 per 1M input tokens (illustrative)
        "outputPrice": 0.0000008,  # $0.80 per 1M output tokens (illustrative)
    },
    {
        "modelName": "qwen2.5:1.5b",
        "matchPattern": r"(?i)^qwen2\.5:1\.5b$",
        "unit": "TOKENS",
        "inputPrice": 0.0000010,   # $1.00 per 1M input tokens (illustrative)
        "outputPrice": 0.0000040,  # $4.00 per 1M output tokens (illustrative)
    },
]

SAMPLE_TRAFFIC = [
    ("triage", "alice", "How do I reload payment-worker safely without dropping jobs?"),
    ("triage", "bob", "What command checks free disk space when postgres hits 95%?"),
    ("summary", "carol", "Which nginx timeout setting and upstream pool should I check for HTTP 503 spikes?"),
    ("triage", "alice", "How do I inspect valkey-cache eviction stats before changing maxmemory-policy?"),
]


def ensure_model_prices(base_url: str, auth_header: str) -> None:
    """Register illustrative local model rates in Langfuse if not yet defined."""
    req = urllib.request.Request(
        f"{base_url}/api/public/models?limit=100",
        headers={"Authorization": auth_header},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        existing = json.loads(resp.read().decode("utf-8"))

    custom_names = {
        m.get("modelName")
        for m in existing.get("data", [])
        if not m.get("isLangfuseManaged", False)
    }
    for model_def in ILLUSTRATIVE_MODELS:
        if model_def["modelName"] in custom_names:
            continue
        post = urllib.request.Request(
            f"{base_url}/api/public/models",
            data=json.dumps(model_def).encode("utf-8"),
            headers={"Authorization": auth_header, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(post, timeout=15) as resp:
            resp.read()
        print(f"Registered illustrative price for {model_def['modelName']}")


def format_response(raw_answer: str, sources: list[str]) -> str:
    """Normalise whitespace and append the cited runbook filename."""
    cleaned = re.sub(r"\s+", " ", raw_answer).strip()
    source_label = ", ".join(sources) if sources else "none"
    return f"{cleaned}\n[Source: {source_label}]"


def trace_request(
    query: str,
    version: str,
    feature: str,
    user_id: str,
    environment: str,
    model: str,
    top_k: int,
    num_predict: int,
    prompt_path: Path,
    ollama_url: str,
) -> dict:
    """Run one request and record retrieval, generation, and formatting in Langfuse."""
    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = environment
    langfuse = get_client()
    system_prompt = bot.load_system_prompt(prompt_path)

    with langfuse.start_as_current_observation(
        as_type="span",
        name="runbook-ask",
        input={"query": query, "version": version, "feature": feature},
    ) as root:
        trace_id = root.trace_id
        with propagate_attributes(
            user_id=user_id,
            version=version,
            tags=[f"feature:{feature}", f"version:{version}"],
            metadata={"feature": feature, "version": version},
        ):
            with langfuse.start_as_current_observation(
                as_type="span",
                name="retrieve-runbooks",
                input={"query": query, "top_k": top_k},
            ) as retrieval_span:
                docs = bot.retrieve_runbooks(bot.normalise_query(query), top_k=top_k)
                sources = [doc["source"] for doc in docs]
                context_text = "\n\n".join(f"[{doc['source']}]\n{doc['text']}" for doc in docs)
                retrieval_span.update(output={"sources": sources, "context": context_text})

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Excerpt:\n{context_text}\n\nQuestion: {query}"},
            ]
            with langfuse.start_as_current_observation(
                as_type="generation",
                name="ollama-chat",
                model=model,
                input=messages,
            ) as generation:
                raw_answer, prompt_tokens, completion_tokens = bot.call_ollama(
                    messages=messages,
                    model=model,
                    base_url=ollama_url,
                    num_predict=num_predict,
                )
                generation.update(
                    output=raw_answer,
                    model_parameters={"temperature": 0.0, "num_predict": num_predict},
                    usage_details={"input": prompt_tokens, "output": completion_tokens},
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
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cost": bot.compute_cost(model, prompt_tokens, completion_tokens),
        "sources": sources,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Send traced production requests to Langfuse.")
    parser.add_argument("--version", default="v2", help="Release version label (default: v2)")
    parser.add_argument("--env", default=os.environ.get("LANGFUSE_TRACING_ENVIRONMENT", "prod"))
    parser.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", bot.DEFAULT_MODEL))
    parser.add_argument(
        "--trace-ids-out",
        default=str(BASE_DIR / "trace_ids.json"),
        help="Write generated trace IDs to JSON (default: trace_ids.json)",
    )
    args = parser.parse_args()

    pub = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    sec = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
    ollama_url = os.environ.get("OLLAMA_BASE_URL", bot.DEFAULT_BASE_URL)
    if not pub or not sec:
        print("Missing LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY. Copy .env.example to .env.", file=sys.stderr)
        return 1

    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = args.env
    langfuse = get_client()
    try:
        if not langfuse.auth_check():
            print("Langfuse auth_check() failed. Verify keys and LANGFUSE_BASE_URL.", file=sys.stderr)
            return 1
    except Exception as exc:
        print(f"Could not reach Langfuse at {base_url}: {exc}", file=sys.stderr)
        return 1

    token = base64.b64encode(f"{pub}:{sec}".encode("utf-8")).decode("ascii")
    try:
        ensure_model_prices(base_url, f"Basic {token}")
    except urllib.error.URLError as exc:
        print(f"Could not register model prices in Langfuse: {exc}", file=sys.stderr)
        return 1

    prompt_path = BASE_DIR / "prompts" / ("v1.txt" if args.version == "v1" else "system.txt")
    top_k = 2 if args.version == "v1" else 1
    num_predict = 180 if args.version == "v1" else 90

    trace_ids: list[str] = []
    try:
        for idx, (feature, user_id, query) in enumerate(SAMPLE_TRAFFIC, 1):
            res = trace_request(
                query=query,
                version=args.version,
                feature=feature,
                user_id=user_id,
                environment=args.env,
                model=args.model,
                top_k=top_k,
                num_predict=num_predict,
                prompt_path=prompt_path,
                ollama_url=ollama_url,
            )
            trace_ids.append(res["trace_id"])
            print(
                f"  [{idx}/{len(SAMPLE_TRAFFIC)}] version={args.version} feature={feature:7s} "
                f"user={user_id:5s} tokens={res['prompt_tokens']}/{res['completion_tokens']} "
                f"cost=${res['cost']:.6f} trace={res['trace_id'][:12]}"
            )
    except urllib.error.URLError as exc:
        print(f"Could not reach Ollama at {ollama_url}: {exc.reason}", file=sys.stderr)
        return 1
    finally:
        langfuse.flush()

    if args.trace_ids_out and trace_ids:
        Path(args.trace_ids_out).write_text(json.dumps(trace_ids, indent=2) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
