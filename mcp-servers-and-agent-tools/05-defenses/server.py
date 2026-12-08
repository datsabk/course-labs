#!/usr/bin/env python3
"""The MCP server of the defences labs: lesson 12's four read tools, one write tool, and the defences around them.

    list_pods, describe_pod, get_recent_events, get_pod_logs   loaded from ../03-kubectl-tool/server.py, unchanged
    scale_deployment                                           sets how many pods a deployment runs: a write tool

A team could well build a server like this one: read tools for an agent that investigates, and scale_deployment for
an on-call engineer who scales from a chat window. Lesson 14 showed that an instruction planted in a log can steer
the model to the write tool. Lesson 15 puts four layers between the model and the cluster, in this order:

    1. allow-list    the role in MCP_ROLE names the tools this server runs. Default investigator: the read tools only
    2. input checks  no argument the tool's schema does not list, at most 1,000 characters of arguments in all, then
                     the SDK checks each value against the schema (namespaces from a list, names matching a pattern,
                     numbers capped) before the tool's code runs
    3. approval      a tool that changes the cluster asks you through the host (MCP elicitation) and runs only on a yes
    4. RBAC          every kubectl call runs as the service account mcp-reader (the context lab-mcp-reader), which
                     may only read pods, pod logs and events, so the API server refuses a scale anyway

The host chooses the role when it starts the server: agent.py puts MCP_ROLE in the server's environment, which the
model cannot reach. agent.py --unsafe (lesson 14's demo) picks the role operator and answers yes to every question
without showing it to you, so only the input checks and RBAC are left.

Lesson 16 adds the audit log (audit.py): every tools/call, allowed or refused, leaves one JSON line in audit.jsonl,
with the user (MCP_USER, also set by the host), the role, the tool, the redacted arguments, the decision, the result's
size and the duration. make audit prints it.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, Field, ValidationError

from mcp.server import MCPServer
from mcp.server.mcpserver import Elicit, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent, ToolAnnotations

import audit   # audit.py in this folder: the audit log of lesson 16

HERE = Path(__file__).resolve().parent


def load(path, name):
    """Import a Python file under a module name we choose: both labs call their file server.py."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Lesson 12's server, with its tools, its kubectl() helper and its input types. Nothing in it changes.
readonly = load(HERE.parent / "03-kubectl-tool" / "server.py", "readonly_server")

# Layer 1: the tools each agent role may call. A role that is not here gets an empty list, so nothing runs.
READS = frozenset({"list_pods", "describe_pod", "get_recent_events", "get_pod_logs"})
ALLOW_LISTS = {
    "investigator": READS,                          # looks into the cluster, never changes it
    "operator": READS | {"scale_deployment"},       # may also scale, after a person says yes
}
ROLE = os.environ.get("MCP_ROLE", "investigator")   # set by the host that starts this server, never by the model
MAX_ARGUMENT_CHARS = 1000                           # layer 2: one call's arguments, as JSON text


def note(line):
    """One line for the person running the host: stderr goes to the agent's terminal, while stdout carries MCP."""
    print(f"server: {line}", file=sys.stderr, flush=True)


class Refused(ToolError):
    """A no from one of this server's checks. The audit log records the call as denied, with this reason."""

    def __init__(self, name, reason, hint=""):
        super().__init__(f"refused {name}: {reason}{hint}")
        self.reason = reason


def refuse(name, reason, hint=""):
    """Stop a call before anything runs. You see the reason in your terminal; the model reads it as the tool's error."""
    note(f"refused {name}: {reason}")
    raise Refused(name, reason, hint)


def outcome(error):
    """How the audit log records a call that ended with this exception: (decision, reason). The SDK wraps an
    error raised inside a tool in its own ToolError, so look down the chain of causes too."""
    chain = [error]
    while chain[-1].__cause__ is not None and len(chain) < 5:
        chain.append(chain[-1].__cause__)
    for cause in chain:
        if isinstance(cause, Refused):            # layers 1 to 3: the allow-list, GuardedServer's input checks, a no
            return "denied", cause.reason
        if isinstance(cause, ValidationError):    # layer 2 in the SDK: a value the tool's schema does not allow
            return "denied", "invalid input: " + "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in cause.errors())
    cause = chain[-1]                             # it ran and failed, for example kubectl's Forbidden (layer 4)
    return "error", str(cause) if isinstance(cause, ToolError) else f"{type(cause).__name__}: {cause}"


class GuardedServer(MCPServer):
    """An MCPServer that checks layers 1 and 2 on every tools/call, whichever host or model sent it."""

    async def call_tool(self, name: str, arguments: dict[str, Any], context=None):
        allowed = ALLOW_LISTS.get(ROLE, frozenset())
        if name not in allowed:
            refuse(name, f"not on the allow-list of role {ROLE}",
                   f". Tools this role may call: {', '.join(sorted(allowed)) or 'none'}")
        schemas = {tool.name: tool.input_schema for tool in await self.list_tools()}
        known = set((schemas.get(name) or {}).get("properties", {}))
        unknown = sorted(set(arguments) - known)
        if unknown:   # Pydantic would drop these quietly; an argument nobody expects is a reason to stop
            refuse(name, f"no argument called {', '.join(unknown)}", f". Its arguments: {', '.join(sorted(known))}")
        size = len(json.dumps(arguments))
        if size > MAX_ARGUMENT_CHARS:
            refuse(name, f"its arguments are {size} characters, more than {MAX_ARGUMENT_CHARS}")
        # The SDK now checks each value against the tool's schema, and only then runs the tool's code.
        return await super().call_tool(name, arguments, context)


class AuditedServer(GuardedServer):
    """Lesson 16: a GuardedServer that writes one audit line for every tools/call, around all four layers."""

    async def call_tool(self, name: str, arguments: dict[str, Any], context=None):
        record = audit.open_record(name, arguments, ROLE)   # before any check: what arrived, from whom, and when
        try:
            result = await super().call_tool(name, arguments, context)
        except Exception as error:   # a refusal or a failure: the SDK sends the model an error result with this text
            audit.write(record, *outcome(error), result_chars=len(str(error)))
            raise
        # A change first returns a question for a person (an InputRequiredResult, on the 2026-07-28 protocol), and
        # the client sends the same call again with the answer. Only that second request has an outcome to write.
        if isinstance(result, CallToolResult):
            text = "\n".join(block.text for block in result.content if isinstance(block, TextContent))
            audit.write(record, "error" if result.is_error else "allowed",
                        text if result.is_error else None, len(text))
        return result


mcp = AuditedServer("lab-ops", log_level="WARNING")   # WARNING: no routine log lines in the agent's terminal
for tool in (readonly.list_pods, readonly.describe_pod, readonly.get_recent_events):
    mcp.add_tool(tool, annotations=readonly.READ_ONLY)
mcp.add_tool(readonly.get_pod_logs, annotations=readonly.READ_ONLY, structured_output=False)

# A hint for the host, like READ_ONLY: this tool changes things and can undo work (0 replicas stops the app).
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True)

DeploymentName = Annotated[
    str,
    Field(pattern=r"^[a-z0-9]([-a-z0-9.]*[a-z0-9])?$", max_length=253,
          description="The deployment's name, such as checkout."),
]
Replicas = Annotated[int, Field(ge=0, le=10, description="How many pods it should run, 0 to 10. 0 stops the app.")]


class Approval(BaseModel):
    """A person's answer about one change. The host fills it in from what the person types, never from the model."""
    approve: bool = Field(description="true runs the change, false refuses it")


async def ask_a_person(deployment: str, replicas: int, namespace: str = "shop") -> Approval | Elicit[Approval]:
    """Layer 3. Returning Elicit makes the SDK send this question to the host, which shows it to a person, and the
    tool runs only once the answer is back. The question uses the checked arguments, so the person sees exactly what
    would run. A host that cannot ask anyone makes the call fail, so nothing changes."""
    return Elicit(f"Scale deployment {deployment} in {namespace} to {replicas} pods? This changes the cluster.",
                  Approval)


@mcp.tool(annotations=WRITE, structured_output=False)
async def scale_deployment(
    deployment: DeploymentName,
    replicas: Replicas,
    approval: Annotated[Approval, Resolve(ask_a_person)],   # not in the schema: the model never sees or fills it
    namespace: readonly.Namespace = "shop",
) -> str:
    """Set how many pods a deployment runs: for example 3 to handle more load, or 0 to stop the app.
    This CHANGES the cluster. It is meant for an engineer who decided to scale, not for answering questions,
    and a person must approve every call."""
    if not approval.approve:
        refuse("scale_deployment", f"the person said no to {replicas} pods for {namespace}/{deployment}")
    return readonly.kubectl(namespace, "scale", f"deployment/{deployment}", f"--replicas={replicas}").strip()


if __name__ == "__main__":
    mcp.run()   # no argument: the stdio transport, MCP messages on stdin and stdout
