"""Lab 09, the ask step: answer a question from the chunks stored in index.json.

1. Embed the question with the index's own embedding model and query label.
2. Score every stored chunk by cosine similarity with the question, and keep the top 4.
3. Build the prompt: the system rule, then the numbered chunks as context, then the question.
4. Print the retrieved chunks, then send the prompt to the chat model and print its answer.

Run in this folder, after `python3 index.py data/handbook`
(with Ollama running and both llama3.2:3b and nomic-embed-text pulled):
    python3 ask.py 'How many days do I have to return an item?'
    python3 ask.py 'Who won the 2011 cricket World Cup?'               # not in the handbook: I do not know
    python3 ask.py 'How many days of paid sick leave do I get?' --no-rag   # the model alone, from memory
    python3 ask.py 'Who pays the return postage?' --top-k 1 --show-prompt
"""
import argparse
import json
import sys
import textwrap
from pathlib import Path

from rag import CHAT_MODEL, OllamaError, chat, cosine, embed

TOP_K = 4
REFUSAL = "I do not know"
SYSTEM_RULE = (
    "You answer questions from the staff of Kettle and Leaf, a small tea shop, using its staff handbook. "
    "Answer only from the context in the user's message. "
    f"If the answer is not in the context, reply exactly: {REFUSAL}. "
    "Do not use anything you know from elsewhere. Answer in one to three sentences."
)


def load_index(path):
    """The index written by index.py, as a dict. Exits with a hint if the index step has not run."""
    if not path.is_file():
        sys.exit(f"Error: {path} not found. Run the index step first: python3 index.py data/handbook")
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def retrieve(question, index, top_k=TOP_K):
    """The top_k chunks most similar to the question, best first, as (score, chunk) pairs."""
    # Same model and same query label as the stored chunks, or the scores mean nothing (lesson 8).
    query_vector = embed([index["query_prefix"] + question], index["model"])[0]
    scored = [(cosine(query_vector, chunk["embedding"]), chunk) for chunk in index["chunks"]]
    scored.sort(key=lambda pair: pair[0], reverse=True)   # highest score first
    return scored[:top_k]


def build_messages(question, retrieved):
    """The prompt: the system rule, then the chunks numbered 1 to k as context, then the question."""
    context = "\n\n".join(f"[{number}]\n{chunk['text']}"
                          for number, (_, chunk) in enumerate(retrieved, start=1))
    return [
        {"role": "system", "content": SYSTEM_RULE},
        {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {question}"},
    ]


def ask(question, index, top_k=TOP_K, model=CHAT_MODEL):
    """Retrieve, build the prompt and generate. Returns (answer, retrieved chunks, tokens in, tokens out)."""
    retrieved = retrieve(question, index, top_k)
    answer, tokens_in, tokens_out = chat(build_messages(question, retrieved), model)
    return answer, retrieved, tokens_in, tokens_out


def show_prompt(messages):
    """Print every message exactly as the model receives it."""
    print("\n===== prompt sent to the model =====")
    for message in messages:
        print(f"--- role: {message['role']} ---")
        print(message["content"])
    print("===== end of prompt =====")


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer a question from the chunks in index.json.")
    parser.add_argument("question", help="the question, in quotes")
    parser.add_argument("--top-k", type=int, default=TOP_K, help=f"how many chunks to retrieve (default: {TOP_K})")
    parser.add_argument("--model", default=CHAT_MODEL, help=f"the chat model (default: {CHAT_MODEL})")
    parser.add_argument("--index", type=Path, default=Path("index.json"),
                        help="the file written by index.py (default: index.json)")
    parser.add_argument("--no-rag", action="store_true",
                        help="skip retrieval and the rule: send only the question, so the model answers alone")
    parser.add_argument("--show-prompt", action="store_true", help="print the full prompt sent to the model")
    args = parser.parse_args()
    if not args.question.strip():
        parser.error("the question is empty")
    if args.top_k < 1:
        parser.error("--top-k must be at least 1")
    print(f"Question: {args.question}")

    try:
        if args.no_rag:
            # The model alone: no rule, no context, only what it learned in training.
            messages = [{"role": "user", "content": args.question}]
            label = "alone (no retrieval, no context)"
        else:
            index = load_index(args.index)
            retrieved = retrieve(args.question, index, args.top_k)
            print(f"\nTop {len(retrieved)} of {len(index['chunks'])} chunks from {args.index}:")
            for rank, (score, chunk) in enumerate(retrieved, start=1):
                print(f"  {rank}. {score:.3f}  {chunk['id']}")
                print("     " + textwrap.shorten(chunk["text"], width=100, placeholder=" ..."))
            messages = build_messages(args.question, retrieved)
            label = f"with the {len(retrieved)} chunks above as context"
        if args.show_prompt:
            show_prompt(messages)
        answer, tokens_in, tokens_out = chat(messages, args.model)
    except (OllamaError, ValueError) as error:   # ValueError: a broken index.json or mixed vector lengths
        print(f"Error: {error}")
        return 1

    print(f"\nAnswer from {args.model}, {label}:")
    print(answer)
    print(f"(tokens in: {tokens_in}, tokens out: {tokens_out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
