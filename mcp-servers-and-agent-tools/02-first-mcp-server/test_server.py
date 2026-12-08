#!/usr/bin/env python3
"""Automated tests for server.py: they call its tools the way a host does, with no model and no cluster.

    make test        or, with ../.venv active:        python -m unittest -v

Client(server.mcp) connects to the server in memory: no child process and no port. FakeKubectl stands in for
the cluster: it records every command the tool tries to run and plays back the answer, failure or timeout that
a test chooses. Only the Python standard library and the MCP SDK from ../.venv are needed.
"""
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

    def __init__(self, stdout="", returncode=0, stderr="", raises=None):
        self.stdout, self.returncode, self.stderr, self.raises = stdout, returncode, stderr, raises
        self.commands = []

    def __call__(self, command, **options):
        self.commands.append(command)
        if self.raises is not None:
            raise self.raises
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


def text_of(result):
    """The text blocks of a tool result: the part a model reads."""
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))


class SchemaTests(unittest.IsolatedAsyncioTestCase):
    """What a host sees in tools/list: the bottom of the test pyramid."""

    async def list_tools(self):
        with anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                return (await client.list_tools()).tools

    async def test_offers_only_list_nodes(self):
        tools = await self.list_tools()
        self.assertEqual([tool.name for tool in tools], ["list_nodes"])

    async def test_says_it_is_read_only(self):
        tool = (await self.list_tools())[0]
        self.assertTrue(tool.annotations.read_only_hint)
        self.assertIn("Read-only", tool.description)

    async def test_role_is_a_fixed_list(self):
        schema = (await self.list_tools())[0].input_schema
        self.assertEqual(schema["properties"]["role"]["enum"], ["all", "control-plane", "worker"])
        self.assertNotIn("role", schema.get("required", []))


class ToolTests(unittest.IsolatedAsyncioTestCase):
    """tools/call against a fake cluster: good and bad inputs, failures, a timeout and output size."""

    async def call(self, fake, arguments):
        with mock.patch("server.subprocess.run", fake), anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                return await client.call_tool("list_nodes", arguments)

    async def test_returns_node_names(self):
        result = await self.call(FakeKubectl(stdout="lab-control-plane lab-worker"), {})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content, {"result": ["lab-control-plane", "lab-worker"]})

    async def test_role_picks_a_fixed_selector(self):
        fake = FakeKubectl(stdout="lab-worker")
        await self.call(fake, {"role": "worker"})
        self.assertEqual(fake.commands, [["kubectl", "--context", "kind-lab", "get", "nodes",
                                          "-l", "!node-role.kubernetes.io/control-plane",
                                          "-o", "jsonpath={.items[*].metadata.name}"]])

    async def test_bad_role_never_reaches_kubectl(self):
        fake = FakeKubectl()
        result = await self.call(fake, {"role": "all; kubectl delete ns shop"})
        self.assertTrue(result.is_error)
        self.assertIn("Error executing tool list_nodes", text_of(result))
        self.assertEqual(fake.commands, [])

    async def test_kubectl_failure_is_readable(self):
        fake = FakeKubectl(returncode=1, stderr='error: context "kind-lab" does not exist\n')
        result = await self.call(fake, {})
        self.assertTrue(result.is_error)
        self.assertIn('could not list the nodes of kind-lab: error: context "kind-lab" does not exist',
                      text_of(result))

    async def test_missing_kubectl_is_readable(self):
        result = await self.call(FakeKubectl(raises=FileNotFoundError("kubectl")), {})
        self.assertTrue(result.is_error)
        self.assertIn("kubectl is not installed", text_of(result))

    async def test_timeout_is_an_error_not_a_hang(self):
        result = await self.call(FakeKubectl(raises=subprocess.TimeoutExpired("kubectl", 15)), {})
        self.assertTrue(result.is_error)
        self.assertIn("no answer within 15 seconds", text_of(result))

    async def test_too_many_nodes_is_refused_not_cut(self):
        names = " ".join(f"node-{n}" for n in range(1000))
        result = await self.call(FakeKubectl(stdout=names), {})
        self.assertTrue(result.is_error)
        self.assertIn("1000 nodes", text_of(result))
        self.assertLess(len(text_of(result)), 300)   # the error itself stays short

    async def test_largest_allowed_answer_is_complete(self):
        names = " ".join(f"node-{n}" for n in range(server.MAX_NODES))
        result = await self.call(FakeKubectl(stdout=names), {})
        self.assertFalse(result.is_error)
        self.assertEqual(len(result.structured_content["result"]), server.MAX_NODES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
