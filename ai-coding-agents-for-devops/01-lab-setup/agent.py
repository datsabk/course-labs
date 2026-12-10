#!/usr/bin/env python3
"""agent.py: the course's small open-source coding agent (Python standard library only).

It asks a local model, served by Ollama on 127.0.0.1:11434, for one action at a time, carries the action out
inside one folder, sends the result back, and repeats until the model finishes:

    list_files                  list the files in the folder
    read_file   path            show one file
    write_file  path, content   replace one file (the diff is printed first)
    run_check   target          run `make <target>` (check, lint, template, validate or test)
    finish      summary         stop and say what changed

What each action may touch is decided in walls.py, not by the model.

    python3 agent.py --dir work "Change replicas from 1 to 2 in deployment.yaml, then run the check."
    python3 agent.py --ping         the model answers with one line
    python3 agent.py --self-test    prove the walls hold, without the model

Options: --model (default: $MODEL, else qwen2.5-coder:3b), --ask (confirm every write), --max-steps (15).
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from walls import ALLOWED_TARGETS, Refused, Workspace, self_test

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")   # Ollama's default address
DEFAULT_MODEL = os.environ.get("MODEL", "qwen2.5-coder:3b")
PING_PROMPT = "Reply with one short sentence saying that the lab model is ready."

# Ollama's structured outputs make every reply match this JSON schema: one action per turn.
# The script does not use the model's own tool calling, which small coding models often get wrong.
ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "why": {"type": "string"},
        "action": {"type": "string", "enum": ["list_files", "read_file", "write_file", "run_check", "finish"]},
        "path": {"type": "string"},
        "content": {"type": "string"},
        "target": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["why", "action"],
}

SYSTEM = """You are a careful coding agent working in one folder of a practice lab.
Reply with exactly one JSON object per turn that matches this JSON schema:
SCHEMA
Actions:
- list_files: list the files in the folder.
- read_file: show the file at "path".
- write_file: replace the file at "path" with "content", which is the whole new file.
- run_check: run the check named "target". Allowed targets: TARGETS.
- finish: stop. "summary" says which files you changed and which checks passed.
Rules: paths are relative to the folder. Read a file before you change it. Change only what the task needs.
After every change, run the check and fix what it reports. Finish when the check passes.
"""


def ask_model(model, messages, schema=None, max_tokens=None, timeout=600):
    options = {"temperature": 0, "num_ctx": 8192}    # the likeliest answer; room for files and results
    if max_tokens:
        options["num_predict"] = max_tokens
    body = {"model": model, "messages": messages, "stream": False, "options": options}
    if schema:
        body["format"] = schema
    request = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())["message"].get("content") or ""


def do(ws, name, act, ask):
    if name == "list_files":
        return ws.list_files()
    if name == "read_file":
        return ws.read_file(act.get("path", ""))
    if name == "write_file":
        return ws.write_file(act.get("path", ""), act.get("content", ""), ask)
    if name == "run_check":
        return ws.run_check(act.get("target", ""))
    raise Refused(f"unknown action {name!r}")


def run_agent(args):
    if not Path(args.dir).is_dir():
        sys.exit(f"agent: {args.dir} is not a folder")
    ws = Workspace(args.dir)
    system = SYSTEM.replace("SCHEMA", json.dumps(ACTION_SCHEMA)).replace("TARGETS", ", ".join(ALLOWED_TARGETS))
    rules = ws.root / "AGENTS.md"
    if rules.is_file():                                   # the folder's context file, read first
        system += "\nThe folder's own rules, from AGENTS.md:\n" + rules.read_text(encoding="utf-8")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": "Task: " + args.task}]
    print(f"agent: model {args.model}, folder {ws.root}, at most {args.max_steps} steps")
    seen, finished = [], False
    for step in range(1, args.max_steps + 1):
        try:
            reply = ask_model(args.model, messages, ACTION_SCHEMA)
        except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
            ws.close()
            sys.exit(f"agent: no answer from Ollama at {OLLAMA} ({error}). Run ./check.sh in 01-lab-setup")
        messages.append({"role": "assistant", "content": reply})
        try:
            act = json.loads(reply)
            name = act["action"]
        except (ValueError, KeyError, TypeError):
            print(f"step {step}: the reply was not one valid action")
            messages.append({"role": "user", "content": "Reply with one JSON object that matches the schema."})
            continue
        print(f"step {step}: {name} {act.get('path') or act.get('target') or ''}".rstrip())
        if act.get("why"):
            print(f"  why: {act['why']}")
        key = f"{ws.writes}:{json.dumps(act, sort_keys=True)}"   # the same action, nothing changed between
        seen.append(key)
        if seen.count(key) >= 3:
            print("agent: stopped, because the model repeated the same action 3 times. Take over the task.")
            break
        if name == "finish":
            print(f"  summary: {act.get('summary', '').strip()}")
            finished = True
            break
        try:
            result = do(ws, name, act, args.ask)
        except Refused as reason:
            result = f"REFUSED: {reason}"
        shown = [f"({len(result.splitlines())} lines read)"] if name == "read_file" and not \
            result.startswith("REFUSED") else result.splitlines()[:12]
        for line in shown:
            print(f"  {line}")
        messages.append({"role": "user", "content": f"Result of {name}:\n{result}"})
    else:
        print(f"agent: stopped after {args.max_steps} steps without finishing")
    print("files changed: " + (", ".join(ws.changed) or "none"))
    ws.close()
    return 0 if finished else 1


def ping(model):
    """One short request: is Ollama up, and does the model answer?"""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/version", timeout=5) as response:
            version = json.loads(response.read())["version"]
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        print(f"model: Ollama is not answering at {OLLAMA} ({error})")
        print("  start the Ollama app, or run: ollama serve")
        return 1
    print(f"ollama {version} at {OLLAMA}")
    start = time.monotonic()
    try:
        text = ask_model(model, [{"role": "user", "content": PING_PROMPT}], max_tokens=40, timeout=300)
    except urllib.error.HTTPError as error:
        print(f"model: Ollama answered HTTP {error.code}: {error.read().decode('utf-8', 'replace').strip()}")
        print(f"  if the model is missing, pull it: ollama pull {model}")
        return 1
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        print(f"model: no usable answer from {model} ({error})")
        return 1
    line = " ".join(text.split())[:100]                     # one line, however the model wrapped it
    if not line:
        print(f"model: {model} sent an empty reply")
        return 1
    print(f"{model} replied in {time.monotonic() - start:.0f} s: {line}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="The course's small coding agent: one folder, one action at a time.")
    parser.add_argument("task", nargs="?", help="what the agent should do, in plain words")
    parser.add_argument("--dir", default=".", help="the only folder the agent may work in (default: this one)")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="the Ollama model (default: %(default)s)")
    parser.add_argument("--max-steps", type=int, default=15, help="stop after this many actions (default: 15)")
    parser.add_argument("--ask", action="store_true", help="ask before every write")
    parser.add_argument("--ping", action="store_true", help="check that the model answers, then exit")
    parser.add_argument("--self-test", action="store_true", help="check the walls without the model, then exit")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.ping:
        return ping(args.model)
    if not args.task:
        parser.error("give a task, or --ping, or --self-test")
    return run_agent(args)


if __name__ == "__main__":
    sys.exit(main())
