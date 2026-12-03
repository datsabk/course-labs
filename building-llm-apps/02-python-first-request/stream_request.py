"""Lab 02: stream a reply from Ollama and print it as it is written.

Without "stream": false, /api/chat answers with many small JSON objects, one per
line (newline-delimited JSON). Each carries a few characters in
message.content and "done": false; the last one has "done": true and the
token counts and timings.

Run (with the Ollama container from 01-ollama-setup running):
    python3 stream_request.py
    python3 stream_request.py --raw     # print every JSON line instead of only the text
"""
import argparse
import json
import sys

import requests

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3.2:3b"
DEFAULT_PROMPT = "Write a four-line poem about a kettle."


def main() -> int:
    parser = argparse.ArgumentParser(description="Stream a reply from Ollama.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--raw", action="store_true", help="print each JSON line as it arrives")
    parser.add_argument("--timeout", type=float, default=60,
                        help="seconds to wait for the first or the next chunk; default 60")
    args = parser.parse_args()

    # No "stream" key: streaming is the default for /api/chat.
    payload = {"model": args.model, "messages": [{"role": "user", "content": args.prompt}]}

    try:
        # stream=True: return as soon as the headers arrive, and read the body piece by piece.
        response = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, stream=True,
                                 timeout=(5, args.timeout))
    except requests.exceptions.Timeout:
        print(f"Error: no reply from Ollama within {args.timeout:g} seconds (is the model still loading?).")
        return 1
    except requests.exceptions.ConnectionError:
        print(f"Error: cannot connect to Ollama at {OLLAMA_URL}. In 01-ollama-setup run: docker compose up -d")
        return 1

    with response:
        if not response.ok:
            try:
                reason = response.json().get("error", response.text)
            except ValueError:
                reason = response.text
            print(f"Error: Ollama answered HTTP {response.status_code}: {reason}")
            return 1

        chunks = 0
        try:
            for line in response.iter_lines():   # one JSON object per line
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:              # an error after the stream started keeps HTTP 200
                    print(f"\nError from Ollama during the stream: {chunk['error']}")
                    return 1
                chunks += 1
                if args.raw:
                    print(line.decode("utf-8"))
                else:
                    print(chunk["message"]["content"], end="", flush=True)
                if chunk.get("done"):
                    print()
                    print(f"\n{chunks} chunks received. Last chunk: done={chunk['done']}, "
                          f"prompt_eval_count={chunk.get('prompt_eval_count')}, "
                          f"eval_count={chunk.get('eval_count')}")
        except requests.exceptions.RequestException as error:
            # While reading a stream, requests reports a read timeout or a dropped
            # connection as a ConnectionError or ChunkedEncodingError.
            print(f"\nError: the stream broke off after {chunks} chunks ({type(error).__name__}).")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
