#!/usr/bin/env python3
"""A small agent loop: the local model answers your question with the tools of server.py.

    python agent.py "Which nodes are in the cluster?"   ask a question
    python agent.py --prompt explain_nodes              use the server's prompt as the question
    python agent.py --list                              show what the server offers, with each tool's schema

agent.py is the host. It starts server.py as a child process and talks MCP to it over stdio, attaches the
server's resource as background, offers the server's tools to the model through Ollama's /api/chat, runs each
tool call the model asks for and prints every step. Activate the course's virtual environment first:
. ../.venv/bin/activate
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
from mcp.types import TextContent, TextResourceContents

OLLAMA = "http://127.0.0.1:11434"         # Ollama's default address, on this machine only
MODEL = os.environ.get("MODEL", "llama3.2:3b")
MAX_ROUNDS = 5                            # at most 5 model replies per question, so a confused model cannot loop
GUIDE_URI = "lab://cluster-guide"

# How to start the server: with the same Python as this script, so it finds the MCP SDK in ../.venv.
# The child gets only a few environment variables (HOME, PATH and so on), so pass KUBECONFIG on if you set it.
SERVER = StdioServerParameters(
    command=sys.executable,
    args=[str(Path(__file__).with_name("server.py"))],
    env={"KUBECONFIG": os.environ["KUBECONFIG"]} if "KUBECONFIG" in os.environ else None,
)


def chat(messages, tools):
    """One request to the local model. Its reply holds text, tool calls or both."""
    body = {"model": MODEL, "messages": messages, "tools": tools, "stream": False,
            "options": {"temperature": 0}}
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


async def show(client):
    """--list: print what the server offers, the way a host discovers it."""
    for tool in (await client.list_tools()).tools:
        print(f"tool {tool.name}: {tool.description}")
        print(json.dumps(tool.input_schema, indent=2))
    for resource in (await client.list_resources()).resources:
        print(f"resource {resource.uri}: {resource.description}")
    for prompt in (await client.list_prompts()).prompts:
        names = ", ".join(argument.name for argument in prompt.arguments or []) or "none"
        print(f"prompt {prompt.name} (arguments: {names}): {prompt.description}")


async def ask(client, question):
    """The agent loop: ask the model, run the tool calls it asks for, repeat until it answers."""
    tools = (await client.list_tools()).tools
    names = [tool.name for tool in tools]
    offered = [{"type": "function",
                "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}}
               for t in tools]
    print(f"agent: started server.py over stdio; its tools: {', '.join(names)}")

    # The app decides to attach the resource. The model reads it as background; it is not a tool call.
    guide = await client.read_resource(GUIDE_URI)
    background = "".join(c.text for c in guide.contents if isinstance(c, TextResourceContents))
    print(f"agent: attached {GUIDE_URI} as background")

    messages = [
        {"role": "system", "content": "You answer questions about a practice Kubernetes cluster. "
                                      "Use the tools to look facts up; never guess.\n\n" + background},
        {"role": "user", "content": question},
    ]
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
            print(f"agent: {name} returned: {text}")
            messages.append({"role": "tool", "tool_name": name, "content": text})
    print(f"agent: no final answer after {MAX_ROUNDS} model replies, so it stops here")
    return 1


async def main(args):
    async with Client(SERVER) as client:       # starts server.py; leaving the block closes its stdin
        if args.list:
            await show(client)
            return 0
        question = args.question
        if args.prompt:
            # You picked a prompt: the server fills in its template, and the agent sends that as the question.
            rendered = await client.get_prompt(args.prompt, {})
            question = " ".join(m.content.text for m in rendered.messages if isinstance(m.content, TextContent))
            print(f"agent: prompt {args.prompt} gives the question")
        return await ask(client, question)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask the local model a question it answers with server.py's tools.")
    parser.add_argument("question", nargs="?", help='for example: "Which nodes are in the cluster?"')
    parser.add_argument("--prompt", metavar="NAME", help="use the server's prompt NAME as the question")
    parser.add_argument("--list", action="store_true", help="show the server's tools, resources and prompts")
    args = parser.parse_args()
    if not (args.question or args.prompt or args.list):
        parser.error('give a question in quotes, --prompt NAME or --list')
    sys.exit(anyio.run(main, args))
