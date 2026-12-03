"""Lab 12: one streamed, timed call to Ollama's /api/chat, imported by measure.py.

ask() streams the reply, notes when the first piece of text arrives (the time to first token) and when the last
chunk arrives (the latency), and reads Ollama's own fields from that last chunk. Ollama sends every duration in
nanoseconds; ask() divides by 1e9 to return seconds. The only package this file needs is requests.
"""
import json
import time

import requests

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection
READ_TIMEOUT = 300                      # seconds to wait for the first or the next chunk: a cold load plus a long prompt


class OllamaError(Exception):
    """A failed call to Ollama, with a message meant for a person."""


def post(body, stream):
    """POST a JSON body to /api/chat and return the open response, or raise OllamaError."""
    try:
        response = requests.post(f"{OLLAMA_URL}/api/chat", json=body, stream=stream,
                                 timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
    except requests.exceptions.Timeout:
        # Catch Timeout first: a connect timeout is also a kind of ConnectionError.
        raise OllamaError(f"no reply from Ollama within {READ_TIMEOUT} seconds") from None
    except requests.exceptions.ConnectionError:
        raise OllamaError(f"cannot connect to Ollama at {OLLAMA_URL}. Is the container running? "
                          "In 01-ollama-setup run: docker compose up -d") from None
    if not response.ok:
        try:
            reason = response.json().get("error", response.text)   # Ollama puts the reason in "error"
        except ValueError:
            reason = response.text
        response.close()
        hint = ""
        if response.status_code == 404:
            hint = f" Pull it in 01-ollama-setup: docker compose exec ollama ollama pull {body['model']}"
        raise OllamaError(f"Ollama answered HTTP {response.status_code}: {reason}.{hint}")
    return response


def unload(model):
    """Unload the model from memory, so that the next request must load it again: a cold start."""
    post({"model": model, "messages": [], "keep_alive": 0, "stream": False}, stream=False).close()


def keep_alive_value(text):
    """keep_alive as Ollama expects it: whole seconds as a number (0 unloads, negative keeps), or a string like 10m."""
    try:
        return int(text)
    except ValueError:
        return text


def ask(messages, model, num_predict=None, keep_alive=None):
    """One streamed /api/chat call. Returns the answer, timings in seconds and token counts."""
    options = {"temperature": 0}                    # same question, same answer, so runs compare
    if num_predict is not None:
        options["num_predict"] = num_predict        # a hard cap on tokens out
    body = {"model": model, "messages": messages, "options": options}   # no "stream" key: it streams
    if keep_alive is not None:
        body["keep_alive"] = keep_alive_value(keep_alive)

    pieces = []
    first_token = final = None
    start = time.perf_counter()                     # Python's clock for measuring intervals
    with post(body, stream=True) as response:
        try:
            for line in response.iter_lines():      # one JSON object per line
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:                 # an error after the stream started keeps HTTP 200
                    raise OllamaError(f"error during the stream: {chunk['error']}")
                piece = chunk.get("message", {}).get("content", "")
                if piece and first_token is None:
                    first_token = time.perf_counter() - start
                pieces.append(piece)
                if chunk.get("done"):                # the last chunk carries the counts and timings
                    final = chunk
                    break
        except requests.exceptions.RequestException as error:
            raise OllamaError(f"the stream broke off ({type(error).__name__})") from None
    latency = time.perf_counter() - start
    if final is None:
        raise OllamaError("the stream ended without a last chunk")

    eval_ns = final.get("eval_duration", 0)          # Ollama leaves a field out when it is 0, hence get()
    return {
        "cache_hit": False,
        "answer": "".join(pieces).strip(),
        "latency": latency,
        "first_token": latency if first_token is None else first_token,
        "load": final.get("load_duration", 0) / 1e9,          # nanoseconds to seconds
        "prompt": final.get("prompt_eval_duration", 0) / 1e9,  # only the prompt tokens that were not cached
        "gen": eval_ns / 1e9,
        "tokens_in": final.get("prompt_eval_count", 0),        # all tokens in, cached or not
        "tokens_cached": final.get("prompt_eval_cached_count", 0),
        "tokens_out": final.get("eval_count", 0),
        "tokens_per_second": final.get("eval_count", 0) / eval_ns * 1e9 if eval_ns else 0.0,
        "done_reason": final.get("done_reason", ""),           # "length" when num_predict cut the answer
        "fields": {key: value for key, value in final.items() if key != "message"},
    }
