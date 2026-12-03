"""Lab 16: the web UI of lab 15, packaged to run in a container next to Ollama.

The same file as 15-web-ui/app.py with three changes:
- GET /health, a cheap endpoint for the container's health check in docker-compose.yml;
- the hints in the error messages name the Compose commands of this folder;
- INDEX_PATH comes from docker-compose.yml (/data/index.json, in the named volume index-data).

POST /ask takes {"question": "...", "stream": true} and answers in newline-delimited JSON, one event per line:
    {"type": "sources", "sources": [{"number": 1, "label": "03-leave.md, \"Sick leave\"", "score": 0.731}, ...]}
    {"type": "token", "text": " get"}           many of these, in order, as the model writes
    {"type": "done", "status": "answered", "cited": [1], "problems": []}
If Ollama fails after the answer has started, the last line is {"type": "error", "message": "..."} instead.
With "stream": false the answer comes as one JSON object: {"answer", "sources", "status", "problems"}.
A request that cannot be answered gets an HTTP error with {"detail": "a message for a person"}: 400 for an empty or
too long question, 413 for a body over 16 KB, 503 when Ollama does not answer, 500 when the index is missing.

In this lab the Dockerfile starts it with
    uvicorn app:app --host 0.0.0.0 --port 8000
0.0.0.0 means every address of the container, because Docker forwards the published port to the container's own
network address, not to its loopback. docker-compose.yml publishes it on 127.0.0.1:8000 only, so the app is still
reachable from your laptop alone. Open http://localhost:8000.
"""
import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from citations import check_citations, cited_numbers, is_refusal
from rag import CHAT_MODEL, OllamaError, chat_stream, label, retrieve

HERE = Path(__file__).resolve().parent
PAGE = HERE / "static" / "index.html"
INDEX_PATH = Path(os.environ.get("INDEX_PATH", HERE / "index.json"))   # docker-compose.yml: /data/index.json
INDEX_HINT = "docker compose exec app python index.py"
TOP_K = 4
MIN_SCORE = 0.5              # lesson 10's refusal rule: below this best score, refuse without calling the model
MAX_QUESTION_CHARS = 1000    # longer questions cost time and tokens, and can crowd the chunks out of the context
MAX_BODY_BYTES = 16 * 1024   # FastAPI refuses a bigger request body with HTTP 413, before reading all of it
NOT_FOUND = "Not found in the documents."
SYSTEM_RULE = (
    "You answer questions from the staff of Kettle and Leaf, a small tea shop, using its staff handbook. "
    "Answer only from the numbered context chunks in the user's message. "
    "After each sentence, write the number of the chunk it comes from in square brackets, like [2]. "
    f"If the answer is not in the context, reply exactly: {NOT_FOUND} "
    "Do not use anything you know from elsewhere. Answer in one to three sentences."
)

log = logging.getLogger("uvicorn.error")   # uvicorn's own logger, so these lines appear in docker compose logs app
app = FastAPI(title="Kettle and Leaf handbook assistant", max_body_size=MAX_BODY_BYTES)


class AskRequest(BaseModel):
    """The JSON body of POST /ask. FastAPI answers HTTP 422 if it is not JSON or has no question string."""
    question: str
    stream: bool = True        # like Ollama's own API: stream unless asked not to


@lru_cache(maxsize=1)
def get_index():
    """The index, read on the first question and then kept in memory. Restart the app after you rebuild it.

    lru_cache does not keep an exception, so a question asked before the index step only gets the error below.
    """
    if not INDEX_PATH.is_file():
        log.error("%s not found. Run the index step first: %s", INDEX_PATH, INDEX_HINT)
        raise HTTPException(500, f"The document index is missing. Run: {INDEX_HINT}")
    with INDEX_PATH.open(encoding="utf-8") as file:
        return json.load(file)


def build_messages(question, retrieved):
    """The rule, then the chunks numbered [1] to [k] with file name and section, then the question (10-citations)."""
    context = "\n\n".join(f"[{number}] {label(chunk)}\n{chunk['text']}"
                          for number, (_, chunk) in enumerate(retrieved, start=1))
    return [{"role": "system", "content": SYSTEM_RULE},
            {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {question}"}]


def answer_events(question, retrieved):
    """The answer as events the page can show as they come: sources, then tokens, then done (or error)."""
    if retrieved[0][0] < MIN_SCORE:          # nothing in the handbook is close: refuse without calling the model
        yield {"type": "sources", "sources": []}
        yield {"type": "token", "text": NOT_FOUND}
        yield {"type": "done", "status": "refused", "cited": [], "problems": []}
        return
    yield {"type": "sources", "sources": [{"number": number, "label": label(chunk), "score": round(score, 3)}
                                          for number, (score, chunk) in enumerate(retrieved, start=1)]}
    answer = ""
    try:
        for piece in chat_stream(build_messages(question, retrieved), CHAT_MODEL):
            answer += piece
            yield {"type": "token", "text": piece}
    except OllamaError as error:             # HTTP 200 has already been sent, so say it in the stream
        log.warning("POST /ask failed part way through the answer: %s", error)
        yield {"type": "error", "message": "The model server stopped part way through the answer. "
                                           "Please try again."}
        return
    if is_refusal(answer):
        yield {"type": "done", "status": "refused", "cited": [], "problems": []}
        return
    # Plain text cannot be checked against a schema, so check the [n] markers once the whole answer is in.
    count = len(retrieved)
    cited = sorted({number for number in cited_numbers(answer) if 1 <= number <= count})
    yield {"type": "done", "status": "answered", "cited": cited, "problems": check_citations(answer, [], count)}


def collect(events):
    """The same events folded into one JSON object, for "stream": false (handy with curl and in tests)."""
    result = {"answer": "", "sources": [], "status": "", "problems": []}
    for event in events:
        if event["type"] == "sources":
            result["sources"] = event["sources"]
        elif event["type"] == "token":
            result["answer"] += event["text"]
        elif event["type"] == "done":
            result["status"], result["problems"] = event["status"], event["problems"]
            result["sources"] = [source for source in result["sources"] if source["number"] in event["cited"]]
        else:                                # an error event: nothing has been sent yet, so use the status code
            raise HTTPException(503, event["message"])
    return result


@app.get("/")
def page():
    """The one page of the app: a question box, an Ask button, the answer and its sources."""
    return FileResponse(PAGE)


@app.get("/health")
def health():
    """For the health check in docker-compose.yml: HTTP 200 means the web server answers.

    It does not call Ollama, so a slow model never makes the app look broken. index_ready says whether the index
    step has run yet: curl http://localhost:8000/health
    """
    return {"status": "ok", "index_ready": INDEX_PATH.is_file()}


@app.post("/ask")
def ask(request: AskRequest):
    """Check the question, retrieve the chunks, then stream the answer (or return it whole with "stream": false).

    A plain def, not async def: FastAPI runs it in a thread pool, so the blocking calls to Ollama are fine here.
    """
    question = request.question.strip()
    if not question:
        raise HTTPException(400, "Please type a question first.")
    if len(question) > MAX_QUESTION_CHARS:
        raise HTTPException(400, f"Your question is {len(question):,} characters long. "
                                 f"Please keep it to {MAX_QUESTION_CHARS:,} or fewer.")
    index = get_index()
    try:
        retrieved = retrieve(question, index, TOP_K)     # embeds the question: the first call to Ollama
    except OllamaError as error:
        log.warning("POST /ask: %s", error)              # the details, for you, in docker compose logs app
        raise HTTPException(503, "The assistant is not available right now: the model server is not "
                                 "answering. Please try again in a minute.") from None
    except ValueError as error:                           # mixed vector lengths: built with another model
        log.error("POST /ask: %s", error)
        raise HTTPException(500, "The document index does not match the embedding model. "
                                 f"Rebuild it: {INDEX_HINT}") from None
    events = answer_events(question, retrieved)
    if not request.stream:
        return collect(events)
    lines = (json.dumps(event) + "\n" for event in events)  # one JSON object per line, like Ollama's stream
    return StreamingResponse(lines, media_type="application/x-ndjson")
