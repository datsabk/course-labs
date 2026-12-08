#!/usr/bin/env python3
"""An agent that answers questions about the checkout app from Prometheus, and with --kubectl from the cluster too.

    python agent.py "What is the error rate of the checkout service over the last 15 minutes?"
    python agent.py --kubectl "What changed at 10:42 UTC?"   also start the read-only kubectl server of 03
    python agent.py --list                                   show the tools, their schemas and the metric list

agent.py is the host. It starts server.py over stdio, and with --kubectl also ../03-kubectl-tool/server.py with
the read-only kubeconfig from that lab's make setup: one client per server. It attaches the resource
prometheus://metrics as background, offers every tool to the local model through Ollama's /api/chat, runs each
tool call on the server that offers it and prints every step, including the PromQL the model wrote.
Activate the course's virtual environment first: . ../.venv/bin/activate
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from contextlib import AsyncExitStack
from datetime import datetime, timezone
from pathlib import Path

import anyio
from anyio import to_thread

from mcp import Client, StdioServerParameters
from mcp.types import TextContent, TextResourceContents

OLLAMA = "http://127.0.0.1:11434"         # Ollama's default address, on this machine only
MODEL = os.environ.get("MODEL", "llama3.2:3b")
MAX_ROUNDS = 8                            # at most 8 model replies per question, so a confused model cannot loop
CONTEXT_TOKENS = 8192                     # num_ctx: room for the metric list, the tools, the results and the answer
PREVIEW = 240                             # characters of each tool result shown in your terminal
METRICS = "prometheus://metrics"
HERE = Path(__file__).resolve().parent
READ_ONLY_KUBECONFIG = os.environ.get("MCP_KUBECONFIG", str(Path.home() / ".kube" / "lab-mcp-reader.yaml"))

# How to start each server: with this Python, so it finds the MCP SDK in ../.venv. The kubectl server gets the
# read-only kubeconfig, so it acts as the service account mcp-reader, never as you.
SERVERS = {
    "prometheus": StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")]),
    "kubectl": StdioServerParameters(command=sys.executable, args=[str(HERE.parent / "03-kubectl-tool" / "server.py")],
                                     env={"KUBECONFIG": READ_ONLY_KUBECONFIG}),
}

SYSTEM = """You answer an engineer's questions about checkout, a demo web shop app, from its Prometheus metrics.
Never guess a number: get it with a tool, and give the number in your answer.
- Use only the metric names and labels in the metric list below.
- query_prometheus gives values now; a rate over [15m] covers the last 15 minutes.
- query_prometheus_range gives values over a time window, for questions about when something changed.
- The error rate is the share of requests that failed: requests with a 5xx status divided by all requests.
- Example, the CPU each checkout pod used over the last 5 minutes, in seconds per second:
  sum by (pod) (rate(process_cpu_seconds_total{app="checkout"}[5m]))
- An empty result means no series matched, not zero: check the names and labels, then try again.
All times are UTC. The time now is NOW UTC."""

KUBECTL = """
You can also read the cluster with list_pods, get_recent_events, get_pod_logs and describe_pod. For a question
about what changed at a time, read the events, query the metrics around that time, then say what changed and
whether requests failed more than before."""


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


def describe_call(name, arguments):
    """One line for your terminal: the PromQL the model wrote, or the tool call it asked for."""
    if name == "query_prometheus":
        return f"agent: the model wrote PromQL for query_prometheus: {arguments.get('query')}"
    if name == "query_prometheus_range":
        span = f"{arguments.get('minutes', 30)} minutes " + (f"around {arguments['around']}" if arguments.get("around")
                                                             else "up to now")
        return f"agent: the model wrote PromQL for query_prometheus_range ({span}): {arguments.get('query')}"
    return f"agent: the model asks for a tool call: {name} {json.dumps(arguments)}"


async def metric_list(client):
    """The app reads the resource and attaches it; the model never asks for it."""
    try:
        result = await client.read_resource(METRICS)
    except Exception as error:               # the server reports Prometheus errors as an MCP error
        print(f"FAILED: could not read {METRICS} ({error}): run ../01-lab-setup/check.sh")
        return None
    return "".join(c.text for c in result.contents if isinstance(c, TextResourceContents))


async def ask(owners, offered, background, question, kubectl):
    """The agent loop: ask the model, run the tool calls it asks for on the right server, repeat until it answers."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    system = SYSTEM.replace("NOW", now) + (KUBECTL if kubectl else "") + "\n\n" + background
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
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
            print(describe_call(name, arguments))
            if name in owners:
                text = as_text(await owners[name].call_tool(name, arguments))
            else:
                text = f"ERROR: there is no tool called {name}. Use one of: {', '.join(owners)}"
            print(f"agent: {name} returned: {preview(text)}")
            messages.append({"role": "tool", "tool_name": name, "content": text})
    print(f"agent: no final answer after {MAX_ROUNDS} model replies, so it stops here")
    return 1


async def main(args):
    labels = ["prometheus", "kubectl"] if args.kubectl else ["prometheus"]
    async with AsyncExitStack() as stack:      # leaving the block closes every server's stdin
        owners, offered, clients = {}, [], {}
        for label in labels:
            client = clients[label] = await stack.enter_async_context(Client(SERVERS[label]))
            tools = (await client.list_tools()).tools
            for tool in tools:
                owners[tool.name] = client
                offered.append({"type": "function", "function": {
                    "name": tool.name, "description": tool.description or "", "parameters": tool.input_schema}})
                if args.list:
                    print(f"tool {tool.name}: {' '.join((tool.description or '').split())}")
                    print(json.dumps(tool.input_schema, indent=2))
            print(f"agent: started the {label} server over stdio; its tools: {', '.join(t.name for t in tools)}")
        background = await metric_list(clients["prometheus"])
        if background is None:
            return 1
        if args.list:
            print(f"resource {METRICS}:\n{background}")
            return 0
        print(f"agent: attached {METRICS} as background: {background.splitlines()[0]}")
        return await ask(owners, offered, background, args.question, args.kubectl)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask the local model a question it answers with Prometheus tools.")
    parser.add_argument("question", nargs="?", help='for example: "What is the error rate of checkout?"')
    parser.add_argument("--kubectl", action="store_true", help="also start the read-only kubectl server of 03")
    parser.add_argument("--list", action="store_true", help="show the tools, their schemas and the metric list")
    args = parser.parse_args()
    if not (args.question or args.list):
        parser.error("give a question in quotes, or --list")
    if args.kubectl and not Path(READ_ONLY_KUBECONFIG).is_file():
        sys.exit(f"FAILED: no read-only kubeconfig at {READ_ONLY_KUBECONFIG}: run make setup in ../03-kubectl-tool")
    sys.exit(anyio.run(main, args))
