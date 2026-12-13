"""Sends the evidence bundle to the local model with the triage prompt, and prints the answer.

  python3 ask.py out/cart     # reads out/cart/bundle.txt; writes prompt.txt and answer.txt there
  MODEL=<name> python3 ask.py out/cart

The prompt is prompts/triage.md with the bundle placed under its "=== EVIDENCE ==="
line. The model only reads and answers: nothing here touches the cluster.
Python standard library only.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
MODEL = os.environ.get("MODEL", "llama3.2:3b")
PROMPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "triage.md")
SLOT = "=== EVIDENCE ===\n"
OPTIONS = {
    "temperature": 0,    # always the most likely next word: the same bundle gives much the same answer
    "num_ctx": 8192,     # the context window, in tokens: prompt, a full bundle and the answer fit.
                         # Ollama's default can be 4,096, and it cuts input that does not fit.
    "num_predict": 900,  # at most this many tokens of answer, so a rambling answer stops
}


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main(folder):
    with open(PROMPT, encoding="utf-8") as f:
        template = f.read()
    if SLOT not in template:
        sys.exit(f"FAILED: {PROMPT} has no '=== EVIDENCE ===' line to put the bundle under")
    with open(os.path.join(folder, "bundle.txt"), encoding="utf-8") as f:
        bundle = f.read().rstrip("\n")
    prompt = template.replace(SLOT, SLOT + bundle + "\n", 1)
    write(os.path.join(folder, "prompt.txt"), prompt)  # exactly what the model reads

    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                       "stream": False, "options": OPTIONS}).encode()
    request = urllib.request.Request(OLLAMA + "/api/chat", data=body,
                                     headers={"Content-Type": "application/json"})
    start = time.time()
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            reply = json.loads(response.read().decode())
    except urllib.error.HTTPError as err:  # for example 404: the model is not pulled
        sys.exit(f"FAILED: Ollama answered {err.code}: {err.read().decode().strip()}")
    except OSError as err:  # nothing listens on port 11434, or no answer within 10 minutes
        sys.exit(f"FAILED: no answer from Ollama on port 11434: {err}")

    answer = reply.get("message", {}).get("content", "").strip()
    if not answer:
        sys.exit("FAILED: the model's answer was empty: run ./triage.sh again")
    print(answer)
    write(os.path.join(folder, "answer.txt"), answer + "\n")
    cut = " (stopped at num_predict: the answer may be cut off)" if reply.get("done_reason") == "length" else ""
    print(f"\nanswer saved to {folder}/answer.txt ({MODEL}, {time.time() - start:.0f} s){cut}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
