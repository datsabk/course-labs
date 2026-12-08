#!/usr/bin/env python3
"""An agent that investigates the lab cluster with the read-only kubectl tools of server.py.

    python agent.py "Why is the checkout pod failing?"   ask a question
    python agent.py --list                               show the server's tools, with each tool's schema

agent.py is the host. It starts server.py as a child process over stdio with KUBECONFIG set to the read-only
kubeconfig from setup.sh (so the server acts as the service account mcp-reader, never as you), offers the tools
to the local model through Ollama's /api/chat, runs each tool call the model asks for and prints every step.
Run make setup first, and activate the course's virtual environment: . ../.venv/bin/activate
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import anyio
from anyio import to_thread

from mcp import Client, StdioServerParameters
from mcp.types import TextContent

OLLAMA = "http://127.0.0.1:11434"         # Ollama's default address, on this machine only
MODEL = os.environ.get("MODEL", "llama3.2:3b")
MAX_ROUNDS = 8                            # at most 8 model replies per question, so a confused model cannot loop
CONTEXT_TOKENS = 8192                     # num_ctx: room for the question, four tool results and the answer
PREVIEW = 160                             # characters of each tool result shown in your terminal
READ_ONLY_KUBECONFIG = os.environ.get("MCP_KUBECONFIG", str(Path.home() / ".kube" / "lab-mcp-reader.yaml"))

# How to start the server: with this Python, so it finds the MCP SDK in ../.venv, and with the read-only
# kubeconfig. The child gets only a few environment variables (HOME, PATH and so on) plus the ones set here.
SERVER = StdioServerParameters(
    command=sys.executable,
    args=[str(Path(__file__).with_name("server.py"))],
    env={"KUBECONFIG": READ_ONLY_KUBECONFIG},
)

SYSTEM = """You investigate problems in a practice Kubernetes cluster for an engineer. You can only read: no
tool can change anything. Look facts up with the tools; never guess a pod name or a cause.
To find out why a pod is failing:
1. Call list_pods and pick the pod that is not Running or not ready.
2. Call get_recent_events to see what Kubernetes did with that pod.
3. Call get_pod_logs for that pod to read why the app stopped.
4. If the cause is still unclear, call describe_pod to see the pod's command, arguments and last state.
Then answer in at most four sentences: which pod fails, the error it shows, and the exact setting or value
that causes it."""


def chat(messages, tools):
    """One request to the local model. Its reply holds text, tool calls or both."""
    body = {"model": MODEL, "messages": messages, "tools": tools, "stream": False,
            "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS}}
    request = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read())["message"]


def as_text(result):
    """Turn an MCP tool result into the text the model reads."""
    text = "\n".join(block.text for block in result.content if isinstance(block, TextContent))
    if result.is_error:
        return "ERROR: " + text
    if result.structured_content is not None:
        return json.dumps(result.structured_content)
    return text


def preview(text):
    """The start of a tool result on one line, for your terminal. The model gets all of it."""
    flat = " ".join(text.split())
    return flat if len(flat) <= PREVIEW else f"{flat[:PREVIEW]}… ({len(text)} characters in all)"


async def show(client):
    """--list: print what the server offers, the way a host discovers it."""
    for tool in (await client.list_tools()).tools:
        print(f"tool {tool.name}: {' '.join((tool.description or '').split())}")
        print(json.dumps(tool.input_schema, indent=2))


async def ask(client, question):
    """The agent loop: ask the model, run the tool calls it asks for, repeat until it answers."""
    tools = (await client.list_tools()).tools
    names = [tool.name for tool in tools]
    offered = [{"type": "function",
                "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}}
               for t in tools]
    print(f"agent: started server.py over stdio as mcp-reader; its tools: {', '.join(names)}")

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    print(f"agent: asking {MODEL}: {question}")
    for _ in range(MAX_ROUNDS):
        try:
            reply = await to_thread.run_sync(chat, messages, offered)   # the HTTP call runs in a thread
        except urllib.error.HTTPError as error:
            print(f"FAILED: Ollama answered HTTP {error.code}: {error.read().decode('utf-8', 'replace').strip()}")
            print(f"  is the model pulled? ollama pull {MODEL}")
            return 1
        except (urllib.error.URLError, OSError) as error:
            print(f"FAILED: no answer from Ollama at {OLLAMA} ({error}): start the Ollama app or run ollama serve")
            return 1
        messages.append(reply)
        calls = reply.get("tool_calls") or []
        if not calls:
            print("answer:", (reply.get("content") or "").strip())
            return 0
        for call in calls:
            name = call["function"]["name"]
            arguments = call["function"].get("arguments") or {}
            print(f"agent: the model asks for a tool call: {name} {json.dumps(arguments)}")
            if name in names:
                text = as_text(await client.call_tool(name, arguments))
            else:
                text = f"ERROR: there is no tool called {name}. Use one of: {', '.join(names)}"
            print(f"agent: {name} returned: {preview(text)}")
            messages.append({"role": "tool", "tool_name": name, "content": text})
    print(f"agent: no final answer after {MAX_ROUNDS} model replies, so it stops here")
    return 1


async def main(args):
    async with Client(SERVER) as client:       # starts server.py; leaving the block closes its stdin
        if args.list:
            await show(client)
            return 0
        return await ask(client, args.question)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask the local model a question it answers with read-only kubectl tools.")
    parser.add_argument("question", nargs="?", help='for example: "Why is the checkout pod failing?"')
    parser.add_argument("--list", action="store_true", help="show the server's tools and their schemas")
    args = parser.parse_args()
    if not (args.question or args.list):
        parser.error("give a question in quotes, or --list")
    if args.question and not Path(READ_ONLY_KUBECONFIG).is_file():
        sys.exit(f"FAILED: no read-only kubeconfig at {READ_ONLY_KUBECONFIG}: run make setup first")
    sys.exit(anyio.run(main, args))
