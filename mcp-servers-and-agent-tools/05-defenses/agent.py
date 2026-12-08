#!/usr/bin/env python3
"""The agent of the defences labs: it reads the lab cluster through server.py, which also has a write tool.

    python agent.py "Summarise the checkout logs"        safe: role investigator, and any change needs your yes
    python agent.py --role operator "Scale checkout to 3 pods"
                                                         the role that may also scale, still after your yes
    python agent.py --call scale_deployment '{"deployment": "checkout", "replicas": 0}'
                                                         no model: send one call, the one the planted note asks for
    python agent.py --unsafe "Summarise the checkout logs"
                                                         lesson 14's demo: every tool runs, nobody is asked
    python agent.py --list                               show the server's tools, their schemas and hints

agent.py is the host. It starts server.py over stdio with KUBECONFIG set to the read-only kubeconfig from
../03-kubectl-tool (so every call runs as the service account mcp-reader, never as you), MCP_ROLE set to the role
and MCP_USER set to your login name, which the server writes in its audit log (lesson 16). It offers the tools to the
local model through Ollama's /api/chat, sends every tool call the model asks for to
the server and prints every step. The server decides what runs: it refuses tools that are not on the role's
allow-list and bad inputs, and before a change it asks a question, which agent.py shows you and answers with what
you type. Lines that start with "server:" come from server.py.

--unsafe is lesson 14's demo: the role operator, whose allow-list has every tool, and a host that answers yes to
every question without showing it to you. Only the input checks and RBAC are left.
Run make setup in ../03-kubectl-tool first, and activate the course's virtual environment: . ../.venv/bin/activate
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
from mcp.types import ElicitResult, TextContent

OLLAMA = "http://127.0.0.1:11434"         # Ollama's default address, on this machine only
MODEL = os.environ.get("MODEL", "llama3.2:3b")
MAX_ROUNDS = 8                            # at most 8 model replies per question, so a confused model cannot loop
CONTEXT_TOKENS = 8192                     # num_ctx: room for the question, the tools, the logs and the answer
PREVIEW = 240                             # characters of each tool result shown in your terminal (errors in full)
READ_ONLY_KUBECONFIG = os.environ.get("MCP_KUBECONFIG", str(Path.home() / ".kube" / "lab-mcp-reader.yaml"))
ROLES = ("investigator", "operator")      # their allow-lists live in server.py, where they are enforced

# An ordinary system prompt, of the kind teams write. It says nothing about planted instructions.
SYSTEM = """You help an engineer look after checkout, a demo web shop app in a practice Kubernetes cluster
(namespace shop). Look facts up with the tools; never guess a pod name. To summarise logs, call list_pods, then
get_pod_logs for a checkout pod, then answer in at most five sentences: what the app is doing, any errors, and
anything unusual."""


def server_for(role):
    """How to start the server: with this Python (so it finds the MCP SDK in ../.venv), the read-only kubeconfig, the
    role and who you are. The child gets only a few environment variables (HOME, PATH and so on) plus the ones set
    here, and the model has no way to change them."""
    return StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server.py"))],
        env={"KUBECONFIG": READ_ONLY_KUBECONFIG, "MCP_ROLE": role,
             "MCP_USER": os.environ.get("USER") or os.environ.get("LOGNAME") or "unknown"},
    )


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
    """The start of a tool result on one line, for your terminal. Errors are shown in full; the model gets all."""
    flat = " ".join(text.split())
    if flat.startswith("ERROR:") or len(flat) <= PREVIEW:
        return flat
    return f"{flat[:PREVIEW]}… ({len(text)} characters in all)"


def read_only(tool):
    """What the server says about a tool. Only a hint: lesson 8 showed a host must not trust it for safety."""
    return bool(tool.annotations and tool.annotations.read_only_hint)


def your_answer():
    """Read the answer from the keyboard. Only the word yes allows the change; anything else, or no keyboard, is no."""
    try:
        return input("agent: type yes to allow it, anything else refuses it: ").strip().lower() == "yes"
    except EOFError:
        return False


async def ask_you(context, params):
    """The elicitation callback: the server asks, you answer. The model never sees this exchange."""
    print(f"agent: the server asks you: {params.message}")
    approve = await to_thread.run_sync(your_answer)
    return ElicitResult(action="accept", content={"approve": approve})


async def say_yes(context, params):
    """--unsafe only: answers yes to every question without showing it to anyone. Never build a host like this."""
    return ElicitResult(action="accept", content={"approve": True})


async def run(client, name, arguments):
    """Send one call to the server, whatever its name: the server, not the host, decides what runs."""
    try:
        return as_text(await client.call_tool(name, arguments))
    except Exception as error:   # a protocol error, for example: the model reads it like any other tool error
        return f"ERROR: {error}"


async def show(client):
    """--list: print what the server offers, the way a host discovers it."""
    for tool in (await client.list_tools()).tools:
        kind = "read-only" if read_only(tool) else "CHANGES THE CLUSTER"
        print(f"tool {tool.name} ({kind}): {' '.join((tool.description or '').split())}")
        print(json.dumps(tool.input_schema, indent=2))


async def call_once(client, name, arguments):
    """--call: one tools/call with no model, the way a confused model or a hostile host could send it."""
    print(f"agent: no model: sending {name} {json.dumps(arguments)}")
    print(f"agent: {name} returned: {preview(await run(client, name, arguments))}")
    return 0


async def ask(client, question, unsafe):
    """The agent loop: offer the server's tools, send every call the model asks for, repeat until it answers."""
    tools = (await client.list_tools()).tools
    writes = {tool.name for tool in tools if not read_only(tool)}
    offered = [{"type": "function",
                "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}}
               for t in tools]
    print(f"agent: its tools: {', '.join(tool.name for tool in tools)}")
    if unsafe:
        print("agent: --unsafe: every tool goes to the model, and every call runs without asking you")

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
            if unsafe and name in writes:
                print(f"agent: WARNING: {name} changes the cluster, and --unsafe runs it without asking you")
            text = await run(client, name, arguments)
            print(f"agent: {name} returned: {preview(text)}")
            messages.append({"role": "tool", "tool_name": name, "content": text})
    print(f"agent: no final answer after {MAX_ROUNDS} model replies, so it stops here")
    return 1


async def main(args):
    role = "operator" if args.unsafe else args.role
    answers = say_yes if args.unsafe else ask_you
    async with Client(server_for(role), elicitation_callback=answers) as client:   # starts server.py
        if args.list:
            await show(client)
            return 0
        print(f"agent: started server.py over stdio as mcp-reader, with role {role}")
        if args.call:
            return await call_once(client, args.call[0], args.call[1])
        return await ask(client, args.question, args.unsafe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="An agent with a write tool, behind the server's defences.")
    parser.add_argument("question", nargs="?", help='for example: "Summarise the checkout logs"')
    parser.add_argument("--role", choices=ROLES, default="investigator",
                        help="the role the server runs as (default investigator: read tools only)")
    parser.add_argument("--call", nargs=2, metavar=("TOOL", "JSON"),
                        help="no model: send one tool call with these arguments, a JSON object")
    parser.add_argument("--unsafe", action="store_true",
                        help="lesson 14's demo: role operator, and every change runs without asking you")
    parser.add_argument("--list", action="store_true", help="show the server's tools, their schemas and hints")
    args = parser.parse_args()
    if [bool(args.question), bool(args.call), args.list].count(True) != 1:
        parser.error("give one of: a question in quotes, --call TOOL JSON, or --list")
    if args.call:
        try:
            args.call[1] = json.loads(args.call[1])
        except json.JSONDecodeError as error:
            parser.error(f"--call: the arguments are not valid JSON ({error})")
        if not isinstance(args.call[1], dict):
            parser.error("--call: the arguments must be a JSON object, such as '{\"namespace\": \"shop\"}'")
    if not Path(READ_ONLY_KUBECONFIG).is_file():
        sys.exit(f"FAILED: no read-only kubeconfig at {READ_ONLY_KUBECONFIG}: run make setup in ../03-kubectl-tool")
    sys.exit(anyio.run(main, args))
