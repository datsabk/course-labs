"""Lab 13: the shared parts of the RAG app, imported by index.py and attack_demo.py.

The same file as 10-citations/rag.py, plus load_index(), retrieve() and label() from 10-citations/ask_with_sources.py.
chat() takes fmt, the "format" field of 04-structured-json ("json" or a JSON schema), so the guarded reply can be
constrained to the answer-and-sources shape. The only package this file needs is requests.
"""
import json
import math
import sys

import requests

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
EMBED_MODEL = "nomic-embed-text"        # the embedding model from lesson 8
CHAT_MODEL = "llama3.2:3b"              # the chat model from lesson 1
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection

# nomic-embed-text was trained with a task label at the start of every text: "search_document: " for the
# texts you search through and "search_query: " for the text you search with (see lesson 8).
DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


class OllamaError(Exception):
    """A failed call to Ollama, with a message meant for a person."""


def _post(path, body, timeout):
    """POST a JSON body to Ollama and return its JSON reply, or raise OllamaError."""
    try:
        response = requests.post(f"{OLLAMA_URL}{path}", json=body, timeout=(CONNECT_TIMEOUT, timeout))
    except requests.exceptions.Timeout:
        # Catch Timeout first: a connect timeout is also a kind of ConnectionError.
        raise OllamaError(f"no reply from Ollama within {timeout:g} seconds. The first request after a "
                          "start loads the model; try again.") from None
    except requests.exceptions.ConnectionError:
        raise OllamaError(f"cannot connect to Ollama at {OLLAMA_URL}. Is the container running? "
                          "In 01-ollama-setup run: docker compose up -d") from None

    if not response.ok:
        try:
            reason = response.json().get("error", response.text)   # Ollama puts the reason in "error"
        except ValueError:
            reason = response.text
        hint = ""
        if response.status_code == 404:
            hint = f" Pull it in 01-ollama-setup: docker compose exec ollama ollama pull {body['model']}"
        raise OllamaError(f"Ollama answered HTTP {response.status_code}: {reason}.{hint}")
    return response.json()


def embed(texts, model=EMBED_MODEL, timeout=120):
    """One POST to /api/embed with a list of texts. Returns one vector per text, in the same order."""
    vectors = _post("/api/embed", {"model": model, "input": texts}, timeout)["embeddings"]
    if len(vectors) != len(texts):
        raise OllamaError(f"sent {len(texts)} texts but got {len(vectors)} vectors back")
    return vectors


def chat(messages, model=CHAT_MODEL, timeout=300, fmt=None):
    """One POST to /api/chat without streaming. Returns (reply text, tokens in, tokens out).

    Temperature 0 picks the likeliest words, so the same question usually gets the same answer.
    fmt, if given, goes in the "format" field: "json", or a JSON schema as a dictionary (lesson 4).
    The read timeout is generous because a long prompt on a CPU takes a while to read.
    """
    body = {"model": model, "messages": messages, "stream": False, "options": {"temperature": 0}}
    if fmt is not None:
        body["format"] = fmt
    data = _post("/api/chat", body, timeout)
    return data["message"]["content"].strip(), data.get("prompt_eval_count"), data.get("eval_count")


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


def load_index(path):
    """The index written by index.py, as a dict. Exits with a hint if the index step has not run."""
    if not path.is_file():
        sys.exit(f"Error: {path} not found. Run the index step first: python3 index.py data/handbook")
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def retrieve(question, index, top_k):
    """The top_k chunks most similar to the question, best first, as (score, chunk) pairs (as in 09-rag-app)."""
    query_vector = embed([index["query_prefix"] + question], index["model"])[0]
    scored = [(cosine(query_vector, chunk["embedding"]), chunk) for chunk in index["chunks"]]
    scored.sort(key=lambda pair: pair[0], reverse=True)   # highest score first
    return scored[:top_k]


def label(chunk):
    """A chunk's place for a person: its file name and section heading."""
    return f'{chunk["source"]}, "{chunk["section"]}"' if chunk["section"] else chunk["source"]
