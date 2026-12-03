"""Lab 03: a terminal chat with history, a system prompt and trimming.

Each call to /api/chat stands alone: the model remembers nothing between calls.
This script keeps the conversation in a Python list called `messages` and sends
the whole list on every turn, so the model can "remember" what you said.

Run (with the Ollama container from 01-ollama-setup running):
    python3 chat.py                        # history on: the model can recall earlier turns
    python3 chat.py --no-history           # sends only the system prompt and your newest message
    python3 chat.py --max-turns 1          # keeps the system prompt plus the last turn only
    python3 chat.py --system "You are a pirate. Answer in one sentence."
    python3 chat.py --num-ctx 512          # a small context window, to watch it fill up

In the chat, type /history to print the messages list, and /bye (or Ctrl+D) to quit.
"""
import argparse
import sys

import requests

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
DEFAULT_MODEL = "llama3.2:3b"
DEFAULT_SYSTEM = "You are a patient SRE tutor. Answer in at most 3 sentences."
DEFAULT_NUM_CTX = 4096                  # Ollama's default context length on a CPU
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection


def trim(messages, max_turns):
    """Return what to send: the system prompt, the last max_turns turns and the newest message.

    `messages` starts with the system prompt and ends with the user's newest message.
    A turn is one user message plus the assistant's reply, so it is two list items.
    max_turns=None keeps everything; max_turns=0 keeps no earlier turns at all.
    """
    if max_turns is None:
        return list(messages)
    system, rest = messages[:1], messages[1:]
    keep = 2 * max_turns + 1             # earlier turns, plus the newest user message
    return system + rest[-keep:]


def ask(model, messages, num_ctx, read_timeout):
    """Send the messages to /api/chat and return the reply as a dictionary."""
    payload = {
        "model": model,
        "messages": messages,            # the whole conversation we want the model to see
        "stream": False,                 # one complete reply, with the token counts
        "options": {"num_ctx": num_ctx}, # the context window size, in tokens
    }
    response = requests.post(f"{OLLAMA_URL}/api/chat", json=payload,
                             timeout=(CONNECT_TIMEOUT, read_timeout))
    if not response.ok:
        try:
            reason = response.json().get("error", response.text)
        except ValueError:
            reason = response.text
        raise RuntimeError(f"Ollama answered HTTP {response.status_code}: {reason}")
    return response.json()


def show_history(messages):
    """Print the stored messages list, one line per message."""
    print(f"     messages list: {len(messages)} items")
    for i, message in enumerate(messages):
        text = message["content"].replace("\n", " ")
        if len(text) > 70:
            text = text[:67] + "..."
        print(f"     [{i}] {message['role']:<9} {text}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Chat with a local model in your terminal.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="model name exactly as `ollama list` shows it")
    parser.add_argument("--system", default=DEFAULT_SYSTEM, help="the system prompt: standing instructions")
    parser.add_argument("--no-history", action="store_true",
                        help="send only the system prompt and your newest message (same as --max-turns 0)")
    parser.add_argument("--max-turns", type=int, default=None,
                        help="send only the last N turns (the system prompt is always kept)")
    parser.add_argument("--num-ctx", type=int, default=DEFAULT_NUM_CTX,
                        help=f"context window size in tokens; default {DEFAULT_NUM_CTX}")
    parser.add_argument("--timeout", type=float, default=120,
                        help="seconds to wait for each reply (the read timeout); default 120")
    args = parser.parse_args()

    if not args.system.strip():
        parser.error("--system must not be empty")
    if args.max_turns is not None and args.max_turns < 0:
        parser.error("--max-turns must be 0 or more")
    max_turns = 0 if args.no_history else args.max_turns

    if max_turns is None:
        mode = "on, all turns"
    elif max_turns == 0:
        mode = "off (only the system prompt and your newest message are sent)"
    else:
        mode = f"last {max_turns} turn(s) plus the system prompt"
    print(f"Chatting with {args.model} (num_ctx {args.num_ctx}). History: {mode}.")
    print("Type /history to see the messages list, /bye to quit.\n")

    # The conversation. It starts with the system prompt and grows by two items per turn.
    messages = [{"role": "system", "content": args.system}]
    turn = 0

    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):   # Ctrl+D or Ctrl+C
            print()
            return 0
        if not text:
            continue
        if text == "/bye":
            return 0
        if text == "/history":
            show_history(messages)
            continue

        messages.append({"role": "user", "content": text})
        to_send = trim(messages, max_turns)
        try:
            data = ask(args.model, to_send, args.num_ctx, args.timeout)
        except requests.exceptions.Timeout:
            messages.pop()                       # forget the question that got no answer
            print(f"Error: no reply from Ollama within {args.timeout:g} seconds. Try again, or raise --timeout.")
            continue
        except requests.exceptions.ConnectionError:
            print(f"Error: cannot connect to Ollama at {OLLAMA_URL}.")
            print("Is the container running? In 01-ollama-setup run: docker compose up -d")
            return 1
        except RuntimeError as error:
            print(f"Error: {error}")
            return 1

        reply = data["message"]["content"]
        messages.append({"role": "assistant", "content": reply})
        turn += 1

        tokens_in = data.get("prompt_eval_count", 0)
        tokens_out = data.get("eval_count", 0)
        used = tokens_in + tokens_out
        print(f"bot> {reply}")
        print(f"     [turn {turn}] sent {len(to_send)} messages | tokens in {tokens_in} | "
              f"tokens out {tokens_out} | context used {used} of {args.num_ctx}")
        dropped = len(messages) - 1 - len(to_send)   # -1: the reply was not sent
        if dropped > 0:
            print(f"     trimmed: {dropped} older messages not sent (the system prompt is always kept)")
        if used >= 0.9 * args.num_ctx:
            print("     warning: near the context limit. Ollama drops the oldest messages it was sent "
                  "(keeping the system prompt) when the prompt does not fit.")
        print()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:                    # Ctrl+C while waiting for a reply
        print()
        sys.exit(130)
