"""Lab 06: a simple AI agent loop with two read-only tools, list_files and read_file.

An agent is the tool-calling loop from 05-tool-calling, repeated until the goal is reached:
call the model; if the reply asks for tools, check them, run them and append the results;
if it asks for none, the reply is the final answer. The model never touches your files:
this script runs the tools, and they can only read inside the sandbox/ folder.

Safety rails:
  - MAX_STEPS: at most this many model calls (default 6, set it in the environment)
  - an allow-list: only the tools in TOOLS can run, whatever the model asks for
  - argument checks: pydantic checks the arguments, and every path must stay inside sandbox/
  - a repeat check: the same call with the same arguments is not run a second time
  - one log line for every tool call and for the final answer

Run (with the Ollama container from 01-ollama-setup running and qwen2.5:3b pulled):
    python3 agent.py 'Which file mentions the refund policy and what does it say?'
    MAX_STEPS=1 python3 agent.py 'Which file mentions the refund policy and what does it say?'
    python3 agent.py 'Show me the text of the file ../agent.py'       # the path check refuses it
    python3 agent.py 'Which file mentions the refund policy and what does it say?' --model llama3.2:3b
"""
import argparse
import json
import os
import sys
from pathlib import Path

import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
DEFAULT_MODEL = "qwen2.5:3b"            # its template keeps the tool list in every prompt
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection
DEFAULT_MAX_STEPS = 6                   # a step is one model call
SANDBOX = (Path(__file__).resolve().parent / "sandbox").resolve()   # the only folder the tools can see
MAX_FILE_CHARS = 4000                   # read_file returns at most this much text

SYSTEM_PROMPT = (
    "You answer questions about the text files in one folder, and you can see them only "
    "through your tools. You work in a loop and may call tools several times: first call "
    "list_files to see the file names, then read_file to read the file that fits the question, "
    "then answer. Answer only from what the tools returned: name the file and quote the exact "
    "sentences that answer the question. If the files do not answer it, say so. "
    "When you have the answer, reply with text and call no tool."
)

# What the model reads about each tool: a name, a description and a JSON schema of its arguments.
TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "list_files",
        "description": "List the names of the text files in the documents folder. Takes no arguments.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read one text file from the documents folder and return its text. "
                       "Use a file name exactly as list_files returns it.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "A file name, for example shipping.md"}},
            "required": ["path"],
        },
    }},
]


class ToolError(Exception):
    """A problem the model should hear about. It goes back as the tool result, not as a crash."""


def inside_sandbox(path_text):
    """Turn a path from the model into a full path, and refuse anything outside SANDBOX."""
    full = (SANDBOX / path_text).resolve()   # resolves "..", absolute paths and symlinks first
    if not full.is_relative_to(SANDBOX):
        raise ToolError(f"{path_text!r} is outside the sandbox folder")
    return full


def list_files():
    """Tool 1: the names of the files in the sandbox, sorted. It only reads."""
    names = sorted(p.name for p in SANDBOX.iterdir() if p.is_file() and not p.name.startswith("."))
    return {"files": names}


def read_file(path):
    """Tool 2: the text of one file in the sandbox, at most MAX_FILE_CHARS characters. It only reads."""
    full = inside_sandbox(path)
    if not full.is_file():
        raise ToolError(f"no file {path!r} in the sandbox; call list_files to see the names")
    text = full.read_text(encoding="utf-8", errors="replace")
    result = {"path": path, "text": text[:MAX_FILE_CHARS]}
    if len(text) > MAX_FILE_CHARS:
        result["truncated"] = True
    return result


class NoArgs(BaseModel):
    """list_files takes no arguments, so any argument is an error."""
    model_config = ConfigDict(extra="forbid")


class ReadFileArgs(BaseModel):
    """read_file takes one short, non-empty path and nothing else."""
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=200)


# The tool registry, which is also the allow-list: name -> (function, class that checks its arguments).
TOOLS = {"list_files": (list_files, NoArgs), "read_file": (read_file, ReadFileArgs)}


def run_tool(name, arguments):
    """Check one tool call against the allow-list and its argument class, then run it."""
    if name not in TOOLS:
        return {"error": f"unknown tool {name!r}; available tools: {sorted(TOOLS)}"}
    func, checker = TOOLS[name]
    try:
        checked = checker.model_validate(arguments)
        return func(**checked.model_dump())
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}"
                             for e in error.errors())
        return {"error": f"invalid arguments for {name}: {problems}"}
    except (ToolError, OSError, ValueError) as error:
        return {"error": str(error)}


def summarize(result):
    """A short summary of a tool result for the step log."""
    if "error" in result:
        return f"error: {result['error']}"
    if "files" in result:
        return f"{len(result['files'])} files: {', '.join(result['files'])}"
    return f"{len(result['text'].splitlines())} lines of {result['path']}"


def ask(model, messages, read_timeout):
    """One model call: send the history and the tool list to /api/chat, return the reply's message."""
    payload = {"model": model, "messages": messages, "tools": TOOL_SPECS,
               "stream": False, "options": {"temperature": 0}}
    response = requests.post(f"{OLLAMA_URL}/api/chat", json=payload,
                             timeout=(CONNECT_TIMEOUT, read_timeout))
    if not response.ok:
        try:
            reason = response.json().get("error", response.text)
        except ValueError:
            reason = response.text
        raise RuntimeError(f"Ollama answered HTTP {response.status_code}: {reason}")
    return response.json()["message"]


def run_agent(goal, model, max_steps, read_timeout):
    """The agent loop. Returns the final answer, or None when MAX_STEPS stops it first."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": goal}]
    seen = set()                                        # calls already run, for the repeat check
    for step in range(1, max_steps + 1):
        message = ask(model, messages, read_timeout)     # call the model
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:                               # no tool wanted: this is the answer
            print(f"[step {step}] answer: the model replied with text")
            return (message.get("content") or "").strip()
        messages.append(message)                         # keep the request in the history
        for call in tool_calls:                          # check and run each tool, append its result
            function = call.get("function") or {}
            name = function.get("name") or "unknown"
            arguments = function.get("arguments") or {}
            key = (name, json.dumps(arguments, sort_keys=True))
            if key in seen:
                result = {"error": "repeated call: its result is already above; use it, or answer"}
            else:
                seen.add(key)
                result = run_tool(name, arguments)
            print(f"[step {step}] {name} {json.dumps(arguments, ensure_ascii=False)} -> {summarize(result)}")
            tool_message = {"role": "tool", "tool_name": name, "content": json.dumps(result, ensure_ascii=False)}
            if call.get("id"):
                tool_message["tool_call_id"] = call["id"]
            messages.append(tool_message)
    return None                                          # the step limit came first


def main() -> int:
    parser = argparse.ArgumentParser(description="A simple AI agent that answers questions about the files in sandbox/.")
    parser.add_argument("goal", help="for example: 'Which file mentions the refund policy and what does it say?'")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="model name exactly as `ollama list` shows it")
    parser.add_argument("--timeout", type=float, default=120,
                        help="seconds to wait for each reply (the read timeout); default 120")
    args = parser.parse_args()

    try:
        max_steps = int(os.environ.get("MAX_STEPS", DEFAULT_MAX_STEPS))
    except ValueError:
        max_steps = 0
    if max_steps < 1:
        print("Error: MAX_STEPS must be a whole number of at least 1, for example MAX_STEPS=6.")
        return 2
    if not SANDBOX.is_dir():
        print(f"Error: the sandbox folder is missing: {SANDBOX}")
        return 2

    print(f"Goal: {args.goal}")
    print(f"Model: {args.model} | MAX_STEPS={max_steps} | tools: {', '.join(TOOLS)} | folder: sandbox/")
    try:
        answer = run_agent(args.goal, args.model, max_steps, args.timeout)
    except requests.exceptions.Timeout:
        print(f"Error: no reply from Ollama within {args.timeout:g} seconds. Try again, or raise --timeout.")
        return 1
    except requests.exceptions.ConnectionError:
        print(f"Error: cannot connect to Ollama at {OLLAMA_URL}.")
        print("Is the container running? In 01-ollama-setup run: docker compose up -d")
        return 1
    except RuntimeError as error:
        print(f"Error: {error}")
        return 1

    if answer is None:
        print(f"Stopped: reached MAX_STEPS={max_steps} before a final answer. "
              "Read the log above, then raise MAX_STEPS or make the goal simpler.")
        return 1
    print(f"Answer: {answer}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:                    # Ctrl+C while waiting for a reply
        print()
        sys.exit(130)
