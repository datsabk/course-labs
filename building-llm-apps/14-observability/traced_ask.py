"""Lab 14: the RAG app of 09-rag-app, observed. Every request appends one JSON line to logs/app.jsonl.

The line holds a request id, the model, the prompt version, the ids of the retrieved chunks, the token counts, the
outcome and two timed spans, retrieve and generate, so you can see where the time went. It stores the sizes of the
question and the answer, not their text, unless you add --log-text.

Run in this folder, after `python3 index.py data/handbook`
(with Ollama running and both llama3.2:3b and nomic-embed-text pulled):
    python3 traced_ask.py 'What is the leave policy?'
    python3 traced_ask.py 'Who won the 2011 cricket World Cup?'   # outcome: refused
    python3 traced_ask.py 'What is the leave policy?' --top-k 34  # a runaway prompt: every chunk of the handbook
    python3 traced_ask.py 'What is the leave policy?' --otel      # optional: the spans also go to Jaeger
Then summarise the log: python3 summarize_logs.py
"""
import argparse
import sys
from pathlib import Path

from observe import SERVICE_NAME, RequestTrace, otel_tracer
from rag import CHAT_MODEL, OllamaError, chat, load_index, retrieve

TOP_K = 4
REFUSAL = "I do not know"
PROMPT_VERSION = "rag-v1"    # change it whenever SYSTEM_RULE or build_messages() changes, so logs can be compared
SYSTEM_RULE = (              # the rule of 09-rag-app/ask.py, word for word
    "You answer questions from the staff of Kettle and Leaf, a small tea shop, using its staff handbook. "
    "Answer only from the context in the user's message. "
    f"If the answer is not in the context, reply exactly: {REFUSAL}. "
    "Do not use anything you know from elsewhere. Answer in one to three sentences."
)
OTEL_ENDPOINT = "http://localhost:4318/v1/traces"   # Jaeger's OTLP over HTTP port, from docker-compose.yml
JAEGER_UI = "http://localhost:16686"
BAR_WIDTH = 40                                       # characters for the whole request in the printed waterfall


def build_messages(question, retrieved):
    """The prompt of 09-rag-app: the system rule, then the chunks numbered 1 to k as context, then the question."""
    context = "\n\n".join(f"[{number}]\n{chunk['text']}" for number, (_, chunk) in enumerate(retrieved, start=1))
    return [{"role": "system", "content": SYSTEM_RULE},
            {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {question}"}]


def ask(question, index, args, trace):
    """Retrieve, build the prompt and generate, with retrieve and generate timed as spans.

    Returns (the fields of the log line, the answer). The answer is None when a step failed.
    """
    fields = {"model": args.model, "prompt_version": PROMPT_VERSION, "question_chars": len(question),
              "top_k": args.top_k}
    try:
        with trace.span("retrieve", {"app.top_k": args.top_k}):
            retrieved = retrieve(question, index, args.top_k)
        fields["chunks"] = [chunk["id"] for _, chunk in retrieved]    # ids, such as 03-leave.md#89, not the text
        fields["best_score"] = round(retrieved[0][0], 3)
        messages = build_messages(question, retrieved)               # a few microseconds: not worth a span
        with trace.span("generate", {"gen_ai.operation.name": "chat", "gen_ai.provider.name": "ollama",
                                     "gen_ai.request.model": args.model}) as otel_span:
            reply = chat(messages, args.model)
            if otel_span is not None:                                # only with --otel
                otel_span.set_attribute("gen_ai.usage.input_tokens", reply["prompt_tokens"])
                otel_span.set_attribute("gen_ai.usage.output_tokens", reply["completion_tokens"])
    except (OllamaError, ValueError) as error:   # ValueError: a broken index.json or mixed vector lengths
        return {**fields, "outcome": "error", "error": str(error)[:200]}, None
    answer = reply["text"]
    outcome = "refused" if answer.lower().startswith(REFUSAL.lower()) else "answered"
    fields.update(prompt_tokens=reply["prompt_tokens"], completion_tokens=reply["completion_tokens"],
                  load_ms=reply["load_ms"], outcome=outcome, answer_chars=len(answer))
    return fields, answer


def show_spans(record):
    """Print the spans as a text waterfall: each bar starts where its span started, all on one time scale."""
    total = max(record["latency_ms"], 1.0)
    per_char = total / BAR_WIDTH
    print(f"\nSpans, {total / 1000:.2f} s in all (one # is {per_char / 1000:.2f} s):")
    for span in record["spans"]:
        offset = " " * int(span["start_ms"] / per_char)
        bar = "#" * max(1, round(span["duration_ms"] / per_char))
        print(f"  {span['name']:<9} starts {span['start_ms'] / 1000:5.2f} s  takes "
              f"{span['duration_ms'] / 1000:5.2f} s  |{offset}{bar}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer a question from index.json and log it as one JSON line.")
    parser.add_argument("question", help="the question, in quotes")
    parser.add_argument("--top-k", type=int, default=TOP_K, help=f"how many chunks to retrieve (default: {TOP_K})")
    parser.add_argument("--model", default=CHAT_MODEL, help=f"the chat model (default: {CHAT_MODEL})")
    parser.add_argument("--index", type=Path, default=Path("index.json"), help="the file written by index.py")
    parser.add_argument("--log", type=Path, default=Path("logs/app.jsonl"),
                        help="the log file, one JSON line per request (default: logs/app.jsonl)")
    parser.add_argument("--log-text", action="store_true",
                        help="also log the question and the answer; only where your data policy allows it")
    parser.add_argument("--otel", action="store_true",
                        help="also send the spans to Jaeger with OpenTelemetry (pip install -r requirements-otel.txt)")
    parser.add_argument("--otel-endpoint", default=OTEL_ENDPOINT,
                        help=f"where --otel sends spans, OTLP over HTTP (default: {OTEL_ENDPOINT})")
    args = parser.parse_args()
    if not args.question.strip():
        parser.error("the question is empty")
    if args.top_k < 1:
        parser.error("--top-k must be at least 1")

    index = load_index(args.index)
    tracer, provider = otel_tracer(args.otel_endpoint) if args.otel else (None, None)
    try:
        trace = RequestTrace(tracer)
        print(f"Question: {args.question}")
        with trace.request({"app.prompt_version": PROMPT_VERSION, "gen_ai.request.model": args.model}):
            fields, answer = ask(args.question, index, args, trace)
        if args.log_text:              # off by default: questions can hold personal data
            fields["question"] = args.question
            fields["answer"] = answer
        record = trace.write(args.log, fields)

        print(f"Request id: {record['request_id']}")
        if answer is None:
            print(f"\nError: {record['error']}")
        else:
            print(f"Retrieved: {', '.join(record['chunks'])}")
            print(f"\nAnswer from {args.model}:\n{answer}")
            print(f"\nTokens: {record['prompt_tokens']} in, {record['completion_tokens']} out. "
                  f"Outcome: {record['outcome']}.")
        show_spans(record)
        print(f"\nAppended 1 line to {args.log}")
        if provider is not None:
            print(f"Sending {len(record['spans']) + 1} spans to {args.otel_endpoint} (service {SERVICE_NAME}). "
                  f"Open {JAEGER_UI}/trace/{record['request_id']}")
    finally:
        if provider is not None:
            provider.shutdown()        # sends the spans still waiting in the batch before the script ends
    return 1 if answer is None else 0


if __name__ == "__main__":
    sys.exit(main())
