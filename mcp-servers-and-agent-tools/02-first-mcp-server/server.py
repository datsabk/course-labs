#!/usr/bin/env python3
"""A first MCP server for the lab cluster: one tool, one resource and one prompt.

A host such as agent.py starts this file as a child process and talks MCP to it over stdio. Started by hand
(python server.py), it prints nothing and waits for a host on stdin: press Ctrl+D to close stdin and stop it.
`make inspect` starts it under the MCP Inspector, and test_server.py (`make test`) calls its tools in memory.
"""
import subprocess
from typing import Annotated, Literal

from pydantic import Field

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

mcp = MCPServer("lab-cluster", log_level="WARNING")   # WARNING: no routine log lines in the agent's terminal

# The model's input picks one of these fixed label selectors. Its text never reaches kubectl.
SELECTORS = {
    "all": [],
    "control-plane": ["-l", "node-role.kubernetes.io/control-plane"],
    "worker": ["-l", "!node-role.kubernetes.io/control-plane"],
}

# The most names one answer may hold. A bigger answer would crowd the model's context, so the tool refuses
# with a clear error instead of sending a list that silently leaves nodes out.
MAX_NODES = 100


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def list_nodes(
    role: Annotated[
        Literal["all", "control-plane", "worker"],
        Field(description="Which nodes to list: all, only control-plane nodes or only worker nodes."),
    ] = "all",
) -> list[str]:
    """List the names of the nodes in the lab Kubernetes cluster. Read-only: it changes nothing."""
    command = ["kubectl", "--context", "kind-lab", "get", "nodes", *SELECTORS[role],
               "-o", "jsonpath={.items[*].metadata.name}"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=15)
    except FileNotFoundError:
        raise ToolError("kubectl is not installed or not on PATH") from None
    except subprocess.TimeoutExpired:
        raise ToolError("kubectl got no answer within 15 seconds: is Docker running?") from None
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or ["no error message"])[0][:200]
        raise ToolError(f"kubectl could not list the nodes of kind-lab: {reason}")
    names = done.stdout.split()
    if len(names) > MAX_NODES:
        raise ToolError(f"the cluster has {len(names)} nodes, more than the {MAX_NODES} this tool returns, "
                        "so it sends none rather than a cut list")
    return names


GUIDE = """# The lab cluster
- A disposable practice cluster made by kind on this laptop. Its kubectl context is kind-lab.
- Namespace shop runs the demo app checkout (two pods). Namespace monitoring runs Prometheus.
- Node names are not listed here: look them up with the list_nodes tool.
"""


@mcp.resource("lab://cluster-guide", mime_type="text/markdown")
def cluster_guide() -> str:
    """What the lab cluster is and what runs in it, for the app to attach as background."""
    return GUIDE


@mcp.prompt(title="Explain the cluster's nodes")
def explain_nodes(audience: str = "a new engineer") -> str:
    """Ask the assistant to find the cluster's nodes and explain them simply."""
    return (f"Use the list_nodes tool to find the nodes of the lab cluster. Then explain to {audience}, "
            "in at most three sentences, what a node is and what each node in this cluster does.")


if __name__ == "__main__":
    mcp.run()   # no argument: the stdio transport, MCP messages on stdin and stdout
