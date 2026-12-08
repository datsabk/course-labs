#!/usr/bin/env python3
"""Automated tests for server.py: they call its tools the way a host does, with no model and no cluster.

    make test        or, with ../.venv active:        python -m unittest -v

Client(server.mcp) connects to the server in memory. FakeKubectl stands in for the cluster: it records every
command a tool tries to run and plays back the answer a test chooses. The tests check that every command runs as
mcp-reader with a read verb, that bad inputs never reach kubectl, and that results stay small.
"""
import json
import subprocess
import unittest
from unittest import mock

import anyio

from mcp import Client
from mcp.types import TextContent

import server

WAIT = 10   # seconds: a call that takes longer than this fails the test instead of hanging it


class FakeKubectl:
    """Replaces subprocess.run in server.py: records each command and returns a canned answer."""

    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr
        self.commands = []

    def __call__(self, command, **options):
        self.commands.append(command)
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


def text_of(result):
    """The text blocks of a tool result: the part a model reads."""
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))


def make_pod(name, ready=True, waiting=None, restarts=0, command=None, env=None):
    """A pod as kubectl get pod -o json returns it, cut down to the fields server.py reads."""
    state = {"waiting": {"reason": waiting}} if waiting else {"running": {"startedAt": "2026-12-08T10:00:00Z"}}
    last = {"terminated": {"reason": "Error", "exitCode": 1, "finishedAt": "2026-12-08T10:41:50Z"}} if waiting else {}
    return {
        "metadata": {"name": name},
        "spec": {"nodeName": "lab-control-plane", "containers": [{
            "name": "checkout", "image": "ghcr.io/stefanprodan/podinfo:6.17.0",
            "command": command or ["./podinfo", "--port=9898"], "env": env or []}]},
        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": str(ready)}],
                   "containerStatuses": [{"name": "checkout", "ready": ready, "restartCount": restarts,
                                          "state": state, "lastState": last}]},
    }


class SchemaTests(unittest.IsolatedAsyncioTestCase):
    """What a host sees in tools/list."""

    async def tools(self):
        with anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                return {tool.name: tool for tool in (await client.list_tools()).tools}

    async def test_offers_four_read_only_tools(self):
        tools = await self.tools()
        self.assertEqual(sorted(tools), ["describe_pod", "get_pod_logs", "get_recent_events", "list_pods"])
        for tool in tools.values():
            self.assertTrue(tool.annotations.read_only_hint, tool.name)

    async def test_namespace_is_a_fixed_list(self):
        schema = (await self.tools())["list_pods"].input_schema
        self.assertEqual(schema["properties"]["namespace"]["enum"], ["shop", "monitoring"])

    async def test_pod_name_follows_the_kubernetes_rule(self):
        pod = (await self.tools())["get_pod_logs"].input_schema["properties"]["pod"]
        self.assertEqual(pod["pattern"], "^[a-z0-9]([-a-z0-9.]*[a-z0-9])?$")
        self.assertEqual(pod["maxLength"], 253)

    async def test_tail_lines_is_capped_at_200(self):
        lines = (await self.tools())["get_pod_logs"].input_schema["properties"]["tail_lines"]
        self.assertEqual((lines["minimum"], lines["maximum"], lines["default"]), (1, 200, 50))


class ToolTests(unittest.IsolatedAsyncioTestCase):
    """tools/call against a fake cluster."""

    async def call(self, fake, name, arguments):
        with mock.patch("server.subprocess.run", fake), anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                return await client.call_tool(name, arguments)

    async def test_every_command_runs_as_mcp_reader_with_a_read_verb(self):
        cases = [("list_pods", {}, json.dumps({"items": []})),
                 ("describe_pod", {"pod": "checkout-1"}, json.dumps(make_pod("checkout-1"))),
                 ("get_recent_events", {"namespace": "monitoring"}, json.dumps({"items": []})),
                 ("get_pod_logs", {"pod": "checkout-1"}, "one log line\n")]
        for name, arguments, stdout in cases:
            fake = FakeKubectl(stdout=stdout)
            result = await self.call(fake, name, arguments)
            self.assertFalse(result.is_error, text_of(result))
            (command,) = fake.commands
            self.assertEqual(command[:4], ["kubectl", "--context", "lab-mcp-reader", "--namespace"])
            self.assertIn(command[5], ("get", "logs"), name)

    async def test_list_pods_shows_the_crashing_pod(self):
        pods = {"items": [make_pod("checkout-a"), make_pod("checkout-b", False, "CrashLoopBackOff", 4)]}
        result = await self.call(FakeKubectl(stdout=json.dumps(pods)), "list_pods", {})
        self.assertEqual(result.structured_content["result"][1],
                         {"pod": "checkout-b", "status": "CrashLoopBackOff", "ready": "0/1", "restarts": 4})

    async def test_a_flag_as_pod_name_never_reaches_kubectl(self):
        fake = FakeKubectl()
        result = await self.call(fake, "get_pod_logs", {"pod": "--kubeconfig=/home/you/.kube/config"})
        self.assertTrue(result.is_error)
        self.assertEqual(fake.commands, [])

    async def test_too_many_lines_are_refused(self):
        fake = FakeKubectl()
        result = await self.call(fake, "get_pod_logs", {"pod": "checkout-1", "tail_lines": 5000})
        self.assertTrue(result.is_error)
        self.assertEqual(fake.commands, [])

    async def test_logs_keep_the_newest_lines_within_the_limit(self):
        logs = "".join(f"line {n:03d} " + "x" * 90 + "\n" for n in range(200))
        result = await self.call(FakeKubectl(stdout=logs), "get_pod_logs", {"pod": "checkout-1", "tail_lines": 200})
        text = text_of(result)
        self.assertLess(len(text), server.MAX_LOG_CHARS + 100)
        self.assertTrue(text.startswith("["), text[:80])
        self.assertIn("line 199", text)
        self.assertNotIn("line 000", text)

    async def test_a_long_log_line_is_cut(self):
        result = await self.call(FakeKubectl(stdout="y" * 1000 + "\n"), "get_pod_logs", {"pod": "checkout-1"})
        self.assertIn("700 more characters cut", text_of(result))

    async def test_describe_hides_secret_values(self):
        pod = make_pod("checkout-1", command=["./podinfo", "--db-password=dummy-value-1"],
                       env=[{"name": "API_TOKEN", "value": "dummy-value-2"}])
        result = await self.call(FakeKubectl(stdout=json.dumps(pod)), "describe_pod", {"pod": "checkout-1"})
        container = result.structured_content["containers"][0]
        self.assertEqual(container["command"], ["./podinfo", "--db-password=<hidden>"])
        self.assertEqual(container["env_names"], ["API_TOKEN"])
        self.assertNotIn("dummy-value", json.dumps(result.structured_content))

    async def test_a_missing_pod_says_what_to_do(self):
        fake = FakeKubectl(returncode=1, stderr='Error from server (NotFound): pods "checkout-9" not found\n')
        result = await self.call(fake, "get_pod_logs", {"pod": "checkout-9"})
        self.assertTrue(result.is_error)
        self.assertIn("Call list_pods to get the exact pod names", text_of(result))

    async def test_events_are_the_newest_fifteen_oldest_first(self):
        events = [{"metadata": {}, "lastTimestamp": f"2026-12-08T10:{m:02d}:00Z", "type": "Warning",
                   "reason": "BackOff", "involvedObject": {"kind": "Pod", "name": "checkout-1"},
                   "message": f"event {m}", "count": 1} for m in range(20)]
        result = await self.call(FakeKubectl(stdout=json.dumps({"items": events[::-1]})), "get_recent_events", {})
        lines = result.structured_content["result"]
        self.assertEqual(len(lines), server.MAX_EVENTS)
        self.assertEqual(lines[0], "2026-12-08T10:05:00 Warning BackOff pod/checkout-1: event 5")
        self.assertTrue(lines[-1].startswith("2026-12-08T10:19:00"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
