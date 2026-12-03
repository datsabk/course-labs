"""Lab 02 (optional): the same model through Ollama's OpenAI-compatible endpoint.

Ollama also serves /v1/chat/completions, the request shape that many hosted
APIs and client libraries use. Code written for such an API can usually be
pointed at your laptop by changing only the base URL (and the model name).

Run (with the Ollama container from 01-ollama-setup running):
    python3 openai_compat.py
"""
import sys

import requests

BASE_URL = "http://localhost:11434/v1"   # a hosted API would have its own base URL here
API_KEY = "ollama"                       # clients expect a key; the local server ignores it
MODEL = "llama3.2:3b"


def main() -> int:
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "Explain in two sentences what an API is."}],
    }
    try:
        response = requests.post(
            f"{BASE_URL}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {API_KEY}"},
            timeout=(5, 120),
        )
    except requests.exceptions.Timeout:
        print("Error: no reply within 120 seconds. Try again: the first request loads the model.")
        return 1
    except requests.exceptions.ConnectionError:
        print(f"Error: cannot connect to {BASE_URL}. In 01-ollama-setup run: docker compose up -d")
        return 1

    if not response.ok:
        print(f"Error: HTTP {response.status_code}: {response.text}")
        return 1

    data = response.json()
    # Same model, different envelope: the text sits in choices[0].message.content.
    print(data["choices"][0]["message"]["content"])
    usage = data.get("usage")
    if usage:
        print(f"\nusage: prompt_tokens={usage.get('prompt_tokens')}, "
              f"completion_tokens={usage.get('completion_tokens')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
