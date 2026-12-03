"""Lab 02: your first request to a local LLM from Python.

Sends one chat message to Ollama's /api/chat endpoint with "stream": false,
prints the reply and the token counts, and turns the usual failures into
short, friendly messages instead of a traceback.

Run (with the Ollama container from 01-ollama-setup running):
    python3 first_request.py
    python3 first_request.py --prompt "Name three uses of a hash map."
    python3 first_request.py --model llama3.2        # a model you have not pulled: HTTP 404
    python3 first_request.py --timeout 0.5           # a read timeout that is far too short
"""
import argparse
import sys

import requests

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
DEFAULT_MODEL = "llama3.2:3b"
DEFAULT_PROMPT = "Explain in two sentences what an API is."
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection


def main() -> int:
    parser = argparse.ArgumentParser(description="Send one chat message to Ollama and print the reply.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="model name exactly as `ollama list` shows it")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, help="the question to send")
    parser.add_argument("--timeout", type=float, default=120,
                        help="seconds to wait for the reply (the read timeout); default 120")
    args = parser.parse_args()

    # The order slip: which model, the conversation so far, and one reply instead of a stream.
    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": args.prompt}],
        "stream": False,
    }

    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,                             # requests turns the dict into a JSON body
            timeout=(CONNECT_TIMEOUT, args.timeout),  # (connect, read) in seconds
        )
    except requests.exceptions.Timeout:
        # Catch Timeout first: a connect timeout is also a kind of ConnectionError.
        print(f"Error: no reply from Ollama within {args.timeout:g} seconds.")
        print("The first request after a start loads the model into memory. Try again, or raise --timeout.")
        return 1
    except requests.exceptions.ConnectionError:
        print(f"Error: cannot connect to Ollama at {OLLAMA_URL}.")
        print("Is the container running? In 01-ollama-setup run: docker compose up -d")
        return 1

    if not response.ok:
        # Ollama puts the reason in an "error" field of a JSON body.
        try:
            reason = response.json().get("error", response.text)
        except ValueError:
            reason = response.text
        print(f"Error: Ollama answered HTTP {response.status_code}: {reason}")
        if response.status_code == 404:
            print("Check the name with `docker compose exec ollama ollama list` in 01-ollama-setup,")
            print(f"or download it with `docker compose exec ollama ollama pull {args.model}`.")
        return 1

    data = response.json()
    print(data["message"]["content"])
    print()
    seconds = data.get("total_duration", 0) / 1e9   # durations are in nanoseconds
    print(f"prompt_eval_count={data.get('prompt_eval_count')} (tokens in), "
          f"eval_count={data.get('eval_count')} (tokens out), "
          f"done={data.get('done')}, {seconds:.1f} s in total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
