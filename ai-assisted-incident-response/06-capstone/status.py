"""Drafts a status update for people outside the incident, with the local model. It posts nothing.

  python3 status.py              # status.sh --draft runs it
  MODEL=<name> python3 status.py

The model reads prompts/status.md with four things filled in, all redacted with
../03-triage/redact.py: the newest AI summary in ../04-alerts/summaries.log, the notes of
the last hour in ../05-postmortem/notes.txt (lines that start with a full UTC time, as
note.sh writes them), the updates already posted in status.txt, and the time of the next
update, 15 minutes from now. out/status-prompt.txt holds exactly what it read. You check
every word, then post your own version with ./status.sh "text". Python standard library only.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "03-triage"))
from redact import redact  # noqa: E402  (the redaction rules of lesson 7)

OLLAMA = "http://127.0.0.1:11434"
MODEL = os.environ.get("MODEL", "llama3.2:3b")
PROMPT = os.path.join(HERE, "prompts", "status.md")
SUMMARIES = os.path.join(HERE, "..", "04-alerts", "summaries.log")
NOTES = os.path.join(HERE, "..", "05-postmortem", "notes.txt")
POSTED = os.path.join(HERE, "status.txt")
OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 200}
FORMAT = ("Affected:", "Doing:", "Next update:")


def newest_summary():
    """The header and three lines of the newest FIRING entry in summaries.log, without the raw alert."""
    if not os.path.isfile(SUMMARIES):
        return "(no AI summary yet)"
    with open(SUMMARIES, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    heads = [i for i, line in enumerate(lines) if line.startswith("=== ") and " | FIRING | " in line]
    if not heads:
        return "(no AI summary yet)"
    out = [lines[heads[-1]]]
    for line in lines[heads[-1] + 1:]:
        if line.startswith(("---", "===")):
            break
        out.append(line)
    return "\n".join(out)


def recent(path, since):
    """The lines of notes.txt or status.txt that start with a full UTC time at or after since."""
    out = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    t = datetime.strptime(line[:20], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if t >= since:
                    out.append(line.rstrip())
    return "\n".join(out) or "(none)"


def main():
    now = datetime.now(timezone.utc)
    next_update = f"{now + timedelta(minutes=15):%H:%M}Z"
    with open(PROMPT, encoding="utf-8") as f:
        prompt = f.read()
    blocks = [("=== AI SUMMARY ===\n", newest_summary()), ("=== NOTES ===\n", recent(NOTES, now - timedelta(hours=1))),
              ("=== UPDATES SO FAR ===\n", recent(POSTED, now - timedelta(hours=1))),
              ("=== NEXT UPDATE ===\n", next_update)]
    redacted = 0
    for slot, text in blocks:
        if slot not in prompt:
            sys.exit(f"FAILED: prompts/status.md has no {slot.strip()!r} line")
        clean, found = redact(text)
        redacted += sum(found.values())
        prompt = prompt.replace(slot, slot + clean.rstrip("\n") + "\n", 1)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "status-prompt.txt"), "w", encoding="utf-8") as f:
        f.write(prompt)  # exactly what the model reads

    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                       "stream": False, "options": OPTIONS}).encode()
    request = urllib.request.Request(OLLAMA + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    start = time.time()
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            answer = json.loads(response.read().decode()).get("message", {}).get("content", "").strip()
    except urllib.error.HTTPError as err:  # for example 404: the model is not pulled
        sys.exit(f"FAILED: Ollama answered {err.code}: {err.read().decode().strip()}")
    except OSError as err:
        sys.exit(f"FAILED: no answer from Ollama on port 11434: {err}")

    found = {}
    for line in answer.splitlines():
        line = line.replace("**", "").strip()  # small models like **bold** labels
        for prefix in FORMAT:
            if line.lower().startswith(prefix.lower()) and prefix not in found:
                found[prefix] = f"{prefix} {line[len(prefix):].strip()}"
    print(f"== DRAFT status update by {MODEL} ({time.time() - start:.0f} s, {redacted} values redacted), not posted:")
    print("\n".join(found[p] for p in FORMAT) if len(found) == 3 else answer)
    if len(found) < 3:
        print("WARNING: not the three lines asked for: read it with care")
    elif next_update not in found["Next update:"]:
        print(f"WARNING: the next update time is not {next_update}, the one asked for")
    print("== Check every word against your notes: no cause nobody confirmed, no promised fix time.")
    print('Then post your own version: ./status.sh "Affected: ... Doing: ... Next update: by ..."')


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit(__doc__)
    main()
