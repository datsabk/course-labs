#!/usr/bin/env python3
"""A read-only kubectl MCP server: four narrow tools for looking into pods in the lab cluster.

    list_pods            the pods of a namespace, with status, ready containers and restarts
    describe_pod         one pod's containers: image, command, state and last crash (no environment values)
    get_recent_events    the newest events of a namespace, one line each
    get_pod_logs         the newest log lines of one pod, at most 200, trimmed to fit the model's context

The host (agent.py, or the MCP Inspector through `make inspect`) starts this file over stdio and sets KUBECONFIG
to the read-only kubeconfig that setup.sh writes. Every kubectl call names the context lab-mcp-reader, which
exists only in that file, so the server never falls back to your own admin access: without the file, every tool
returns an error. The narrow tools keep the model on task; the API server's RBAC check keeps it read-only.
"""
import json
import re
import subprocess
from typing import Annotated, Any, Literal

from pydantic import Field

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

mcp = MCPServer("lab-kubectl", log_level="WARNING")   # WARNING: no routine log lines in the agent's terminal

CONTEXT = "lab-mcp-reader"   # the only context in setup.sh's kubeconfig: the service account mcp-reader
TIMEOUT = 15                 # seconds per kubectl call
MAX_PODS = 50                # list_pods refuses a bigger answer instead of sending a cut list
MAX_EVENTS = 15              # get_recent_events keeps the newest 15
MAX_LINE = 300               # characters kept from each log line or event line
MAX_LOG_CHARS = 4000         # characters of log text per call, roughly 1,000 tokens; the newest lines are kept

READ_ONLY = ToolAnnotations(read_only_hint=True)   # a hint for the host; RBAC is what enforces it

Namespace = Annotated[
    Literal["shop", "monitoring"],
    Field(description="The namespace: shop (the demo app checkout) or monitoring (Prometheus)."),
]
# The Kubernetes rule for pod names. It also stops a "name" such as --kubeconfig=... being read as a kubectl flag.
PodName = Annotated[
    str,
    Field(pattern=r"^[a-z0-9]([-a-z0-9.]*[a-z0-9])?$", max_length=253,
          description="The exact pod name, as list_pods returns it."),
]
# A flag whose name suggests a secret, such as --db-password=test: describe_pod shows the flag, not the value.
SECRET_FLAG = re.compile(r"(?i)^(--?[\w.-]*(?:password|passwd|secret|token|key)[\w.-]*=).+$")


def cut(text, limit=MAX_LINE):
    """Keep the first `limit` characters of one line, and say how many were cut."""
    text = text.rstrip()
    if len(text) <= limit:
        return text
    return f"{text[:limit]} …[{len(text) - limit} more characters cut]"


def hint(reason):
    """A next step for the common failures, so the model (or you) can act on the error."""
    if "(NotFound)" in reason:
        return ". Call list_pods to get the exact pod names."
    if f'context "{CONTEXT}"' in reason:
        return ". The read-only kubeconfig is missing: run make setup in 03-kubectl-tool."
    if "Unauthorized" in reason or "must be logged in" in reason:
        return ". The token has expired: run make setup again."
    if "(Forbidden)" in reason:
        return ". The account mcp-reader may only read pods, pod logs and events."
    return ""


def kubectl(namespace, *args):
    """Run one read-only kubectl command as mcp-reader in one namespace and return what it prints."""
    command = ["kubectl", "--context", CONTEXT, "--namespace", namespace, *args]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        raise ToolError("kubectl is not installed or not on PATH") from None
    except subprocess.TimeoutExpired:
        raise ToolError(f"kubectl got no answer within {TIMEOUT} seconds: is Docker running?") from None
    if done.returncode != 0:
        reason = cut((done.stderr.strip().splitlines() or ["no error message"])[0])
        raise ToolError(f"kubectl failed: {reason}{hint(reason)}")
    return done.stdout


def pod_status(pod):
    """The pod's status in one word, close to kubectl get pods: a waiting or exit reason beats the phase."""
    if pod["metadata"].get("deletionTimestamp"):
        return "Terminating"
    for status in pod["status"].get("containerStatuses") or []:
        state = status.get("state") or {}
        for key in ("waiting", "terminated"):
            reason = (state.get(key) or {}).get("reason")
            if reason:
                return reason
    return pod["status"].get("phase", "Unknown")


def state_text(state):
    """One container state as a short phrase, such as 'terminated: Error, exit code 1, at ...'."""
    if not state:
        return "none"
    if "running" in state:
        return f"running since {state['running'].get('startedAt', '?')}"
    if "waiting" in state:
        return f"waiting: {state['waiting'].get('reason', '?')}"
    done = state.get("terminated") or {}
    return f"terminated: {done.get('reason', '?')}, exit code {done.get('exitCode', '?')}, at {done.get('finishedAt', '?')}"


def hide_value(arg):
    """--db-password=test becomes --db-password=<hidden>: the model needs to see the flag, never the value."""
    return SECRET_FLAG.sub(r"\1<hidden>", arg)


@mcp.tool(annotations=READ_ONLY)
def list_pods(namespace: Namespace = "shop") -> list[dict[str, Any]]:
    """List the pods in one namespace with their status, ready containers and restart count. Start here: it
    gives the exact pod names the other tools need. Read-only: it changes nothing."""
    pods = json.loads(kubectl(namespace, "get", "pods", "--output", "json"))["items"]
    if len(pods) > MAX_PODS:
        raise ToolError(f"{namespace} has {len(pods)} pods, more than the {MAX_PODS} this tool returns, "
                        "so it sends none rather than a cut list")
    rows = []
    for pod in pods:
        statuses = pod["status"].get("containerStatuses") or []
        rows.append({
            "pod": pod["metadata"]["name"],
            "status": pod_status(pod),
            "ready": f"{sum(1 for s in statuses if s.get('ready'))}/{len(pod['spec']['containers'])}",
            "restarts": sum(s.get("restartCount", 0) for s in statuses),
        })
    return rows


@mcp.tool(annotations=READ_ONLY)
def describe_pod(pod: PodName, namespace: Namespace = "shop") -> dict[str, Any]:
    """Describe one pod: for each container its image, command and arguments, current state, last state (the
    last crash, with its exit code) and restart count, plus the pod's conditions. Use it after list_pods to see
    how a failing pod is set up. Environment variables are listed by name only, never their values.
    Read-only: it changes nothing."""
    data = json.loads(kubectl(namespace, "get", "pod", pod, "--output", "json"))
    statuses = {s["name"]: s for s in data["status"].get("containerStatuses") or []}
    containers = []
    for spec in data["spec"]["containers"]:
        status = statuses.get(spec["name"], {})
        containers.append({
            "name": spec["name"],
            "image": spec.get("image", ""),
            "command": [hide_value(a) for a in spec.get("command", [])],
            "args": [hide_value(a) for a in spec.get("args", [])],
            "env_names": [e["name"] for e in spec.get("env", [])],
            "resources": spec.get("resources", {}),
            "ready": status.get("ready", False),
            "restarts": status.get("restartCount", 0),
            "state": state_text(status.get("state")),
            "last_state": state_text(status.get("lastState")),
        })
    return {
        "pod": pod,
        "namespace": namespace,
        "status": pod_status(data),
        "node": data["spec"].get("nodeName", ""),
        "conditions": {c["type"]: c["status"] for c in data["status"].get("conditions", [])},
        "containers": containers,
    }


def event_time(event):
    """When an event last happened. Events written through the older and newer event APIs fill different fields."""
    series = event.get("series") or {}
    return (event.get("lastTimestamp") or series.get("lastObservedTime") or event.get("eventTime")
            or event["metadata"].get("creationTimestamp") or "")


@mcp.tool(annotations=READ_ONLY)
def get_recent_events(namespace: Namespace = "shop") -> list[str]:
    """Return the newest events in one namespace, oldest first, one line each: time (UTC), type (Normal or
    Warning), reason, object and message. Events record what Kubernetes did, such as starting a container or
    backing off after a crash; the cluster keeps them for about an hour. Read-only: it changes nothing."""
    events = json.loads(kubectl(namespace, "get", "events", "--output", "json"))["items"]
    events.sort(key=event_time)
    lines = []
    for event in events[-MAX_EVENTS:]:
        thing = event.get("involvedObject") or {}
        count = event.get("count") or (event.get("series") or {}).get("count") or 1
        repeats = f" (x{count})" if count > 1 else ""
        message = " ".join(event.get("message", "").split())
        lines.append(cut(f"{event_time(event)[:19]} {event.get('type', '')} {event.get('reason', '')} "
                         f"{thing.get('kind', '').lower()}/{thing.get('name', '')}{repeats}: {message}"))
    return lines or [f"no events in {namespace} in about the last hour"]


@mcp.tool(annotations=READ_ONLY, structured_output=False)
def get_pod_logs(
    pod: PodName,
    namespace: Namespace = "shop",
    tail_lines: Annotated[int, Field(ge=1, le=200, description="How many of the newest lines to fetch, 1 to 200.")] = 50,
) -> str:
    """Return the newest log lines of one pod. For a pod that keeps crashing, they come from its latest attempt
    and usually say why it stopped. Long lines are cut, and if the text is still too long the oldest lines are
    left out, with a note saying how many. Read-only: it changes nothing."""
    lines = [cut(line) for line in kubectl(namespace, "logs", pod, f"--tail={tail_lines}").splitlines()]
    kept, size = [], 0
    for line in reversed(lines):                 # newest first, so when space runs out the oldest lines go
        if size + len(line) + 1 > MAX_LOG_CHARS:
            break
        kept.append(line)
        size += len(line) + 1
    kept.reverse()
    if not kept:
        return "(the container has written no log lines)"
    note = f"[{len(lines) - len(kept)} older lines left out to stay under {MAX_LOG_CHARS} characters]\n"
    return (note if len(kept) < len(lines) else "") + "\n".join(kept)


if __name__ == "__main__":
    mcp.run()   # no argument: the stdio transport, MCP messages on stdin and stdout
