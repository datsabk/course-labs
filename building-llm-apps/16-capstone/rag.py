"""Lab 16: the shared parts of the RAG app, imported by index.py and app.py.

The same file as 15-web-ui/rag.py with three changes, so that it fits in a container:
- the hints in the error messages name the Compose commands of this folder;
- CHAT_MODEL can be set in the environment, like OLLAMA_URL, so you can try another model without a rebuild;
- the comments say where each setting comes from in docker-compose.yml.
In the app container, docker-compose.yml sets OLLAMA_URL=http://ollama:11434: "ollama" is the name of the other
service, which Docker's DNS on the Compose network turns into that container's address. Inside a container,
localhost is the container itself, so the old default would find nothing there.
The only package this file needs is requests.
"""
import json
import math
import os

import requests

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")   # docker-compose.yml: http://ollama:11434
EMBED_MODEL = "nomic-embed-text"        # the embedding model from lesson 8; change it only with a new index
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3.2:3b")   # the chat model from lesson 1; pull any model you set
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection

# nomic-embed-text was trained with a task label at the start of every text: "search_document: " for the
# texts you search through and "search_query: " for the text you search with (see lesson 8).
DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


class OllamaError(Exception):
    """A failed call to Ollama, with a message meant for a person."""


def _post(path, body, timeout, stream=False):
    """POST a JSON body to Ollama and return the response, or raise OllamaError.

    With stream=True the body is not read yet: the caller reads it line by line and must close the response.
    """
    try:
        response = requests.post(f"{OLLAMA_URL}{path}", json=body, stream=stream,
                                 timeout=(CONNECT_TIMEOUT, timeout))
    except requests.exceptions.Timeout:
        # Catch Timeout first: a connect timeout is also a kind of ConnectionError.
        raise OllamaError(f"no reply from Ollama within {timeout:g} seconds. The first request after a "
                          "start loads the model; try again.") from None
    except requests.exceptions.ConnectionError:
        raise OllamaError(f"cannot connect to Ollama at {OLLAMA_URL}. Is the ollama service running? "
                          "In 16-capstone run: docker compose ps") from None

    if not response.ok:
        try:
            reason = response.json().get("error", response.text)   # Ollama puts the reason in "error"
        except ValueError:
            reason = response.text
        response.close()
        hint = ""
        if response.status_code == 404:
            hint = f" Pull it in 16-capstone: docker compose exec ollama ollama pull {body['model']}"
        raise OllamaError(f"Ollama answered HTTP {response.status_code}: {reason}.{hint}")
    return response


def embed(texts, model=EMBED_MODEL, timeout=120):
    """One POST to /api/embed with a list of texts. Returns one vector per text, in the same order."""
    vectors = _post("/api/embed", {"model": model, "input": texts}, timeout).json()["embeddings"]
    if len(vectors) != len(texts):
        raise OllamaError(f"sent {len(texts)} texts but got {len(vectors)} vectors back")
    return vectors


def chat_stream(messages, model=CHAT_MODEL, timeout=300):
    """POST /api/chat with streaming on, and yield the reply's text piece by piece as the model writes it.

    Without a "stream" key Ollama streams: one JSON object per line, each with a few characters in
    message.content, until one with "done": true (lesson 2). timeout is the longest wait for the next line, so it
    also covers loading the model on the first request. Temperature 0 picks the likeliest words.
    Raises OllamaError when the call fails, also part way through the reply.
    """
    body = {"model": model, "messages": messages, "options": {"temperature": 0}}
    with _post("/api/chat", body, timeout, stream=True) as response:
        try:
            for line in response.iter_lines():          # one JSON object per line, as it arrives
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:                    # an error after the stream started keeps HTTP 200
                    raise OllamaError(f"Ollama stopped part way through the reply: {chunk['error']}")
                text = chunk.get("message", {}).get("content", "")
                if text:
                    yield text
                if chunk.get("done"):
                    return
        except requests.exceptions.RequestException as error:
            # While reading a stream, requests reports a read timeout or a dropped connection like this.
            raise OllamaError(f"the stream from Ollama broke off ({type(error).__name__})") from None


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


def retrieve(question, index, top_k):
    """The top_k chunks most similar to the question, best first, as (score, chunk) pairs (as in 09-rag-app)."""
    query_vector = embed([index["query_prefix"] + question], index["model"])[0]
    scored = [(cosine(query_vector, chunk["embedding"]), chunk) for chunk in index["chunks"]]
    scored.sort(key=lambda pair: pair[0], reverse=True)   # highest score first
    return scored[:top_k]


def label(chunk):
    """A chunk's place for a person: its file name and section heading (as in 10-citations)."""
    return f'{chunk["source"]}, "{chunk["section"]}"' if chunk["section"] else chunk["source"]
