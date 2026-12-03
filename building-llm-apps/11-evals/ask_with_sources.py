"""Lab 11: the app under test, the same file as 10-citations/ask_with_sources.py.

run_eval.py imports ask_with_sources() and calls it once per test question. You can also run this file on its own,
to read one failing question in full: the retrieved chunks, each attempt and, with --show-prompt, the whole prompt.

1. Retrieve the top 4 chunks for the question, as in 09-rag-app.
2. If even the best chunk scores below the threshold, answer "Not found in the documents" without calling the model.
3. Otherwise number the chunks [1] to [4], each with its file name and section, and ask the model for JSON that
   fits the CitedAnswer schema, such as {"answer": "The notice period is one month [1].", "sources": [1]}.
4. Check the reply: the fields with pydantic, then the hard rules of citations.py (every cited number is one of the
   retrieved chunks, and at least one is cited). If a check fails, retry once with the error message, then reject.
5. Print the answer, a Sources list (file name, section and the quoted line) and the key-word check of each claim.

Run in this folder, after `python3 index.py data/handbook`
(with Ollama running and both llama3.2:3b and nomic-embed-text pulled):
    python3 ask_with_sources.py 'What is the notice period for resignation?'
    python3 ask_with_sources.py 'Who won the 2011 cricket World Cup?'                 # refused, model not called
    python3 ask_with_sources.py 'Who won the 2011 cricket World Cup?' --min-score 0   # the model must refuse
    python3 ask_with_sources.py 'Who pays the return postage?' --show-prompt
"""
import argparse
import json
import sys
import textwrap
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from citations import (REFUSAL, best_quote, check_citations, cited_numbers, is_refusal, is_supported,
                       split_claims, support)
from rag import CHAT_MODEL, OllamaError, chat, cosine, embed

TOP_K = 4
MIN_SCORE = 0.5      # refuse without calling the model when the best cosine score is lower; tune it for your data
MAX_ATTEMPTS = 2     # the first try plus one retry with the error message, as in 04-structured-json


class CitedAnswer(BaseModel):
    """The structured result: the answer with [n] markers, and the numbers of the chunks it cites."""
    answer: str = Field(description="One to three sentences, each followed by the number of its chunk, like [2]")
    sources: list[int] = Field(description="The numbers of all the context chunks the answer cites")


SCHEMA = CitedAnswer.model_json_schema()   # sent in "format", and pasted into the prompt as Ollama's docs advise
SYSTEM_RULE = (
    "You answer questions from the staff of Kettle and Leaf, a small tea shop, using its staff handbook. "
    "Answer only from the numbered context chunks in the user's message. "
    "After each sentence, write the number of the chunk it comes from in square brackets, like [2]. "
    "In sources, list the numbers of all the chunks you cited. "
    f'If the answer is not in the context, set answer to exactly "{REFUSAL}" and sources to []. '
    "Do not use anything you know from elsewhere. Answer in one to three sentences. "
    f"Reply with one JSON object that fits this JSON schema:\n{json.dumps(SCHEMA)}"
)


def load_index(path):
    """The index written by index.py, as a dict. Exits with a hint if the index step has not run."""
    if not path.is_file():
        sys.exit(f"Error: {path} not found. Run the index step first: python3 index.py data/handbook")
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def retrieve(question, index, top_k=TOP_K):
    """The top_k chunks most similar to the question, best first, as (score, chunk) pairs (as in 09-rag-app)."""
    query_vector = embed([index["query_prefix"] + question], index["model"])[0]
    scored = [(cosine(query_vector, chunk["embedding"]), chunk) for chunk in index["chunks"]]
    scored.sort(key=lambda pair: pair[0], reverse=True)   # highest score first
    return scored[:top_k]


def label(chunk):
    """A chunk's place for a person: its file name and section heading."""
    return f'{chunk["source"]}, "{chunk["section"]}"' if chunk["section"] else chunk["source"]


def build_messages(question, retrieved):
    """The prompt: the rule, then the chunks numbered [1] to [k] with file name and section, then the question."""
    context = "\n\n".join(f"[{number}] {label(chunk)}\n{chunk['text']}"
                          for number, (_, chunk) in enumerate(retrieved, start=1))
    return [
        {"role": "system", "content": SYSTEM_RULE},
        {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {question}"},
    ]


def parse(reply, count):
    """The reply as a CitedAnswer that passes the hard rules: (result, None), or (None, what is wrong)."""
    try:
        result = CitedAnswer.model_validate_json(reply)   # not JSON, a missing field or a wrong type fails here
    except ValidationError as error:
        return None, "; ".join(f"{'.'.join(str(part) for part in item['loc']) or 'reply'}: {item['msg']}"
                               for item in error.errors())
    problems = check_citations(result.answer, result.sources, count)
    return (None, "; ".join(problems)) if problems else (result, None)


def ask_with_sources(question, index, top_k=TOP_K, min_score=MIN_SCORE, model=CHAT_MODEL,
                     show_prompt=False, log=print):
    """Retrieve, then refuse or generate and check. Returns a dict whose "status" is answered, refused or rejected.

    log receives each progress line; pass log=lambda line: None to keep it quiet.
    """
    retrieved = retrieve(question, index, top_k)
    result = {"question": question, "retrieved": retrieved, "best_score": retrieved[0][0],
              "answer": REFUSAL, "sources": [], "claims": []}
    log(f"\nTop {len(retrieved)} of {len(index['chunks'])} chunks "
        f"(best score {result['best_score']:.3f}, threshold {min_score:.2f}):")
    for number, (score, chunk) in enumerate(retrieved, start=1):
        log(f"  [{number}] {score:.3f}  {label(chunk)}")
    if min_score > 0 and result["best_score"] < min_score:   # the refusal rule; min_score 0 turns it off
        return {**result, "status": "refused", "reason": f"the best match scores {result['best_score']:.3f}, "
                f"below the {min_score:.2f} threshold, so the model was not called"}

    messages = build_messages(question, retrieved)
    if show_prompt:
        for message in messages:
            log(f"--- role: {message['role']} ---\n{message['content']}")
    cited = problem = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        reply = chat(messages, model, fmt=SCHEMA)[0]
        log(f"attempt {attempt}: model replied: {textwrap.shorten(reply, width=300, placeholder=' ...')}")
        cited, problem = parse(reply, len(retrieved))
        if cited is not None:
            log(f"attempt {attempt}: checks passed")
            break
        log(f"attempt {attempt}: rejected: {problem}")
        if attempt < MAX_ATTEMPTS:                # the retry shows the model its reply and what was wrong
            messages = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": f"That reply was rejected: {problem}. "
                                            "Reply again with only the corrected JSON object."}]
    if cited is None:
        return {**result, "status": "rejected",
                "reason": f"the citations did not check out after {MAX_ATTEMPTS} attempts: {problem}"}
    if is_refusal(cited.answer):
        return {**result, "status": "refused",
                "reason": f"the model found no answer in the {len(retrieved)} chunks"}

    claims = []
    for text in split_claims(cited.answer):
        refs = sorted(set(cited_numbers(text)))
        found, wanted = support(text, [retrieved[n - 1][1]["text"] for n in refs])
        claims.append({"text": text, "refs": refs, "found": len(found), "wanted": len(wanted),
                       "supported": bool(refs) and is_supported(found, wanted)})
    sources = []
    for number in sorted(set(cited_numbers(cited.answer)) | set(cited.sources)):
        score, chunk = retrieved[number - 1]
        citing = [claim["text"] for claim in claims if number in claim["refs"]] or [cited.answer]
        sources.append({"number": number, "label": label(chunk), "score": score,
                        "quote": best_quote(chunk["text"], citing)})
    return {**result, "status": "answered", "answer": cited.answer, "sources": sources, "claims": claims}


def show(result):
    """Print the result for a person: the answer, the Sources list and the checks, or the refusal."""
    if result["status"] == "refused":
        print(f"\nNot found in the documents.\n({result['reason']})")
        return
    if result["status"] == "rejected":
        print(f"\nNo answer shown: {result['reason']}.")
        return
    print(f"\nAnswer:\n{result['answer']}\n\nSources:")
    for source in result["sources"]:
        print(f"  [{source['number']}] {source['label']} (score {source['score']:.3f})")
        print(f"      \"{textwrap.shorten(source['quote'], width=200, placeholder=' ...')}\"")
    print(f"\nChecks: every cited number is one of the {len(result['retrieved'])} retrieved chunks.")
    for number, claim in enumerate(result["claims"], start=1):
        if not claim["refs"]:
            print(f"  claim {number} cites nothing  <- uncited, check it by hand")
            continue
        refs = "".join(f"[{n}]" for n in claim["refs"])
        flag = "" if claim["supported"] else "  <- weak support, check it by hand"
        print(f"  claim {number} cites {refs}: {claim['found']} of {claim['wanted']} key words found there{flag}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer a question from index.json, with checked citations.")
    parser.add_argument("question", help="the question, in quotes")
    parser.add_argument("--top-k", type=int, default=TOP_K, help=f"how many chunks to retrieve (default: {TOP_K})")
    parser.add_argument("--min-score", type=float, default=MIN_SCORE,
                        help=f"refuse without calling the model when the best score is lower; 0 turns the rule "
                             f"off (default: {MIN_SCORE})")
    parser.add_argument("--model", default=CHAT_MODEL, help=f"the chat model (default: {CHAT_MODEL})")
    parser.add_argument("--index", type=Path, default=Path("index.json"),
                        help="the file written by index.py (default: index.json)")
    parser.add_argument("--show-prompt", action="store_true", help="print the full prompt sent to the model")
    args = parser.parse_args()
    if not args.question.strip():
        parser.error("the question is empty")
    if args.top_k < 1:
        parser.error("--top-k must be at least 1")
    print(f"Question: {args.question}")

    try:
        index = load_index(args.index)
        result = ask_with_sources(args.question, index, args.top_k, args.min_score, args.model,
                                  show_prompt=args.show_prompt, log=print)
    except (OllamaError, ValueError) as error:   # ValueError: a broken index.json or mixed vector lengths
        print(f"Error: {error}")
        return 1
    show(result)
    return 1 if result["status"] == "rejected" else 0


if __name__ == "__main__":
    sys.exit(main())
