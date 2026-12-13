"""Asks the local model for the incident's timeline or its postmortem draft, from the event list.

  python3 draft.py timeline     # prompts/timeline.md + out/events.txt                -> timeline.md
  python3 draft.py postmortem   # prompts/postmortem.md + out/events.txt + template.md -> postmortem.md
  MODEL=<name> python3 draft.py timeline

The full prompt is saved first, to out/prompt-timeline.txt or out/prompt-postmortem.txt:
exactly what the model read, to check the draft against. A draft that is already there,
perhaps one you reviewed, is moved to out/old/ before the new one is written. The model
only writes text: nothing here touches the cluster. Python standard library only.
"""
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
OLLAMA = "http://127.0.0.1:11434"
MODEL = os.environ.get("MODEL", "llama3.2:3b")
OPTIONS = {
    "temperature": 0,     # the most likely words: the same event list gives much the same draft
    "num_ctx": 8192,      # the context window, in tokens: prompt, event list, template and answer fit
    "num_predict": 1200,  # at most this many tokens of answer, so a rambling draft stops
}
SLOTS = {"timeline": [("=== EVENTS ===\n", "events.txt")],
         "postmortem": [("=== EVENTS ===\n", "events.txt"), ("=== TEMPLATE ===\n", "template.md")]}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def fill(kind):
    """The prompt file with the event list (and the template) placed under their lines."""
    prompt = read(os.path.join(HERE, "prompts", f"{kind}.md"))
    for slot, name in SLOTS[kind]:
        if slot not in prompt:
            sys.exit(f"FAILED: prompts/{kind}.md has no {slot.strip()!r} line")
        text = read(os.path.join(OUT, name) if name == "events.txt" else os.path.join(HERE, name))
        prompt = prompt.replace(slot, slot + text.rstrip("\n") + "\n", 1)
    return prompt


def ask(prompt):
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                       "stream": False, "options": OPTIONS}).encode()
    request = urllib.request.Request(OLLAMA + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            reply = json.loads(response.read().decode())
    except urllib.error.HTTPError as err:  # for example 404: the model is not pulled
        sys.exit(f"FAILED: Ollama answered {err.code}: {err.read().decode().strip()}")
    except OSError as err:  # nothing listens on port 11434, or no answer within 10 minutes
        sys.exit(f"FAILED: no answer from Ollama on port 11434: {err}")
    return reply.get("message", {}).get("content", "").strip(), reply.get("done_reason")


def unfence(answer):
    """Small models often wrap Markdown in ``` fences: keep what is inside."""
    lines = answer.splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        lines = lines[1:-1]
    return "\n".join(lines).strip()


def main(kind):
    if not os.path.isfile(os.path.join(OUT, "events.txt")):
        sys.exit("FAILED: no out/events.txt: run ./draft.sh, which collects it first")
    prompt = fill(kind)
    write(os.path.join(OUT, f"prompt-{kind}.txt"), prompt)

    start = time.time()
    answer, reason = ask(prompt)
    if not answer:
        sys.exit("FAILED: the model's answer was empty: run ./draft.sh again")
    note = (f"> DRAFT by {MODEL} from out/events.txt, {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}. "
            "Not reviewed yet: check every time and claim against out/events.txt, then every sentence "
            "for blame. Delete this line when the review is done.")
    if kind == "timeline":
        text = f"# Timeline (UTC)\n\n{note}\n\n{unfence(answer)}\n"
    else:
        text = (f"{note}\n\n{unfence(answer)}\n\n## Timeline\n\n"
                "See [timeline.md](timeline.md), drafted from the same event list.\n")

    target = os.path.join(HERE, f"{kind}.md")
    if os.path.isfile(target):
        os.makedirs(os.path.join(OUT, "old"), exist_ok=True)
        shutil.move(target, os.path.join(OUT, "old", f"{kind}.md"))
        print(f"your previous {kind}.md is now out/old/{kind}.md")
    write(target, text)
    cut = " (stopped at num_predict: the draft may be cut off)" if reason == "length" else ""
    print(f"{kind}.md written ({MODEL}, {time.time() - start:.0f} s){cut}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in SLOTS:
        sys.exit(__doc__)
    main(sys.argv[1])
