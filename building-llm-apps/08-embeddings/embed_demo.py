"""Lab 08: embeddings from a local model, and how close two meanings are.

Sends three short phrases to Ollama's /api/embed endpoint in one request, prints how long a vector is
and its first few numbers, then the cosine similarity between 'refund policy' and the other two.
embed_chunks.py imports embed() and the task labels from this file, so both scripts send text the same way.

Run (with the Ollama container from 01-ollama-setup running and nomic-embed-text pulled):
    python3 embed_demo.py
    python3 embed_demo.py --other "how to return a parcel"     # add your own phrase to compare
    python3 embed_demo.py --model nomic-embed-txt              # a typo in the name: HTTP 404
"""
import argparse
import math
import sys

import requests

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
DEFAULT_MODEL = "nomic-embed-text"      # without a tag, Ollama uses nomic-embed-text:latest
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection

# nomic-embed-text was trained with a task label at the start of every text: "search_query: " for the
# text you search with and "search_document: " for the texts you search through. Other models have
# their own rules (or none), so the labels belong to the model, like the vectors do.
QUERY_PREFIX = "search_query: "
DOCUMENT_PREFIX = "search_document: "

QUERY = "refund policy"
CANDIDATES = ["money back rules", "office parking"]


class EmbedError(Exception):
    """A failed call to /api/embed, with a message meant for a person."""


def embed(texts, model=DEFAULT_MODEL, timeout=120):
    """One POST to /api/embed with a list of texts. Returns one vector per text, in the same order."""
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/embed",
            json={"model": model, "input": texts},    # "input" takes one string or a list of strings
            timeout=(CONNECT_TIMEOUT, timeout),        # (connect, read) in seconds
        )
    except requests.exceptions.Timeout:
        # Catch Timeout first: a connect timeout is also a kind of ConnectionError.
        raise EmbedError(f"no reply from Ollama within {timeout:g} seconds. The first request after a "
                         "start loads the model; try again.") from None
    except requests.exceptions.ConnectionError:
        raise EmbedError(f"cannot connect to Ollama at {OLLAMA_URL}. Is the container running? "
                         "In 01-ollama-setup run: docker compose up -d") from None

    if not response.ok:
        try:
            reason = response.json().get("error", response.text)   # Ollama puts the reason in "error"
        except ValueError:
            reason = response.text
        hint = ""
        if response.status_code == 404:
            hint = f" Pull it in 01-ollama-setup: docker compose exec ollama ollama pull {model}"
        raise EmbedError(f"Ollama answered HTTP {response.status_code}: {reason}.{hint}")

    vectors = response.json()["embeddings"]   # a list of vectors; each vector is a list of floats
    if len(vectors) != len(texts):
        raise EmbedError(f"sent {len(texts)} texts but got {len(vectors)} vectors back")
    return vectors


def cosine(a, b):
    """Cosine similarity of two vectors: 1.0 is the same direction, 0.0 unrelated, -1.0 opposite."""
    if len(a) != len(b):
        # zip() would quietly stop at the shorter one, so refuse instead.
        raise ValueError(f"vectors of different lengths ({len(a)} and {len(b)}): "
                         "were they made by different models?")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b)


def main() -> int:
    parser = argparse.ArgumentParser(description="Embed three phrases with Ollama and compare their meanings.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="an embedding model you have pulled")
    parser.add_argument("--other", action="append", default=[],
                        help="another phrase to compare with 'refund policy' (you can repeat it)")
    args = parser.parse_args()

    candidates = CANDIDATES + args.other
    # The query gets the query label; the phrases it is compared with are treated as stored documents.
    texts = [QUERY_PREFIX + QUERY] + [DOCUMENT_PREFIX + text for text in candidates]
    try:
        vectors = embed(texts, args.model)
    except EmbedError as error:
        print(f"Error: {error}")
        return 1

    query_vector = vectors[0]
    print(f"Model: {args.model} | {len(texts)} texts in one request -> {len(vectors)} vectors")
    print(f"Each vector has {len(query_vector)} numbers")
    print(f"First 5 numbers for '{QUERY}': " + ", ".join(f"{x:.4f}" for x in query_vector[:5]))
    norm = math.sqrt(sum(x * x for x in query_vector))
    print(f"Norm (its length as an arrow): {norm:.3f}")

    scores = [(cosine(query_vector, vector), text) for vector, text in zip(vectors[1:], candidates)]
    print(f"\nCosine similarity with '{QUERY}':")
    for score, text in sorted(scores, reverse=True):
        print(f"  {score:.3f}  {text}")
    print(f"\nClosest in meaning: '{max(scores)[1]}'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
