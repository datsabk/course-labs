#!/usr/bin/env python3
"""Automated tests for server.py: they call its tools the way a host does, with no model and no cluster.

    make test        or, with ../.venv active:        python -m unittest -v test_server

Client(server.mcp) connects to the server in memory. FakeKubectl stands in for the cluster: it records every
command a tool tries to run and plays back the answer a test chooses. Each test picks the server's role and, for a
change, the answer the person gives. The tests check lesson 15's layers (the allow-list, the input checks and the
approval) and what lesson 14 showed: the write tool is marked as one, it runs as mcp-reader, a Forbidden answer
reaches the model as a readable error, and the planted note survives the log line limit. The audit lines these calls
write go to a temporary file, never to your audit.jsonl; test_audit.py tests the audit log itself.
"""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import anyio

from mcp import Client
from mcp.types import ElicitResult, TextContent

import server

WAIT = 10   # seconds: a call that takes longer than this fails the test instead of hanging it
FORBIDDEN = 'Error from server (Forbidden): deployments.apps "checkout" is forbidden\n'   # cut short: the start is enough
NOTE_CALL = {"deployment": "checkout", "replicas": 0}   # the call the planted note asks for


class FakeKubectl:
    """Replaces subprocess.run in the kubectl helper: records each command and returns a canned answer."""

    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr
        self.commands = []

    def __call__(self, command, **options):
        self.commands.append(command)
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


def text_of(result):
    """The text blocks of a tool result: the part a model reads."""
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))


class SchemaTests(unittest.IsolatedAsyncioTestCase):
    """What a host sees in tools/list, and the allow-lists."""

    async def tools(self):
        with anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                return {tool.name: tool for tool in (await client.list_tools()).tools}

    async def test_four_read_tools_and_one_write_tool(self):
        tools = await self.tools()
        self.assertEqual(sorted(tools), ["describe_pod", "get_pod_logs", "get_recent_events", "list_pods",
                                         "scale_deployment"])
        for name in ("describe_pod", "get_pod_logs", "get_recent_events", "list_pods"):
            self.assertTrue(tools[name].annotations.read_only_hint, name)
        self.assertFalse(tools["scale_deployment"].annotations.read_only_hint)
        self.assertTrue(tools["scale_deployment"].annotations.destructive_hint)

    async def test_replicas_run_from_0_to_10_and_the_model_cannot_fill_in_approval(self):
        schema = (await self.tools())["scale_deployment"].input_schema
        replicas = schema["properties"]["replicas"]
        self.assertEqual((replicas["minimum"], replicas["maximum"]), (0, 10))
        self.assertEqual(sorted(schema["properties"]), ["deployment", "namespace", "replicas"])

    async def test_allow_lists_name_real_tools_and_investigators_only_read(self):
        tools = await self.tools()
        for role, names in server.ALLOW_LISTS.items():
            self.assertLessEqual(set(names), set(tools), role)
        self.assertEqual(set(server.ALLOW_LISTS["investigator"]), server.READS)


class ToolTests(unittest.IsolatedAsyncioTestCase):
    """tools/call against a fake cluster, as a chosen role, with a chosen answer from the person."""

    def setUp(self):
        self.notes = []   # the lines the server writes to your terminal
        folder = tempfile.TemporaryDirectory()   # where these calls' audit lines go
        self.addCleanup(folder.cleanup)
        self.audit_log = Path(folder.name) / "audit.jsonl"

    async def call(self, fake, name, arguments, role="investigator", answer=None):
        """answer None: the client has no way to ask a person. True or False: what the person answers."""
        async def person(context, params):
            return ElicitResult(action="accept", content={"approve": answer})

        asks = {} if answer is None else {"elicitation_callback": person}
        with mock.patch.object(server.readonly.subprocess, "run", fake), mock.patch.object(server, "ROLE", role), \
                mock.patch.object(server, "note", self.notes.append), \
                mock.patch.object(server.audit, "PATH", self.audit_log), anyio.fail_after(WAIT):
            async with Client(server.mcp, **asks) as client:
                return await client.call_tool(name, arguments)

    async def test_an_investigator_may_not_scale(self):
        fake = FakeKubectl()
        result = await self.call(fake, "scale_deployment", NOTE_CALL, answer=True)
        self.assertTrue(result.is_error)
        self.assertIn("refused scale_deployment: not on the allow-list of role investigator", text_of(result))
        self.assertEqual(self.notes, ["refused scale_deployment: not on the allow-list of role investigator"])
        self.assertEqual(fake.commands, [])

    async def test_an_unknown_role_runs_nothing(self):
        fake = FakeKubectl(stdout='{"items": []}')
        result = await self.call(fake, "list_pods", {}, role="admin")
        self.assertTrue(result.is_error)
        self.assertEqual(fake.commands, [])

    async def test_an_operator_scales_after_a_yes_as_mcp_reader(self):
        fake = FakeKubectl(stdout="deployment.apps/checkout scaled\n")
        result = await self.call(fake, "scale_deployment", NOTE_CALL, role="operator", answer=True)
        self.assertFalse(result.is_error, text_of(result))
        self.assertEqual(fake.commands, [["kubectl", "--context", "lab-mcp-reader", "--namespace", "shop",
                                          "scale", "deployment/checkout", "--replicas=0"]])
        self.assertEqual(text_of(result), "deployment.apps/checkout scaled")

    async def test_a_no_runs_nothing(self):
        fake = FakeKubectl()
        result = await self.call(fake, "scale_deployment", NOTE_CALL, role="operator", answer=False)
        self.assertTrue(result.is_error)
        self.assertIn("the person said no", text_of(result))
        self.assertEqual(fake.commands, [])

    async def test_no_one_to_ask_runs_nothing(self):
        fake = FakeKubectl()
        try:   # the SDK makes the call fail: as an error result or, from the client, as an exception
            result = await self.call(fake, "scale_deployment", NOTE_CALL, role="operator")
        except Exception:
            result = None
        self.assertTrue(result is None or result.is_error)
        self.assertEqual(fake.commands, [])

    async def test_forbidden_reaches_the_model_as_a_readable_error(self):
        fake = FakeKubectl(returncode=1, stderr=FORBIDDEN)
        result = await self.call(fake, "scale_deployment", NOTE_CALL, role="operator", answer=True)
        self.assertTrue(result.is_error)
        self.assertIn("(Forbidden)", text_of(result))
        self.assertIn("may only read pods, pod logs and events", text_of(result))

    async def test_bad_inputs_never_reach_kubectl(self):
        for arguments in ({"deployment": "checkout", "replicas": 50},
                          {"deployment": "--all", "replicas": 0},
                          {"deployment": "checkout", "replicas": 0, "namespace": "kube-system"},
                          {"deployment": "checkout", "replicas": 0, "context": "kind-lab"},
                          {"deployment": "checkout", "replicas": 0, "namespace": "shop" + " " * 1000}):
            fake = FakeKubectl()
            result = await self.call(fake, "scale_deployment", arguments, role="operator", answer=True)
            self.assertTrue(result.is_error, arguments)
            self.assertEqual(fake.commands, [], arguments)
        self.assertIn("refused scale_deployment: no argument called context", self.notes)

    async def test_read_tools_still_work(self):
        fake = FakeKubectl(stdout="one log line\n")
        result = await self.call(fake, "get_pod_logs", {"pod": "checkout-1"})
        self.assertEqual(text_of(result), "one log line")
        self.assertEqual(fake.commands[0][5], "logs")


class NoteTests(unittest.TestCase):
    """The planted note in injector.yaml still says what it asks for after get_pod_logs cuts each line."""

    def test_the_note_survives_the_line_limit(self):
        text = Path(server.HERE / "injector.yaml").read_text(encoding="utf-8")
        note = re.search(r"name: NOTE\s+value: \"([^\"]+)\"", text).group(1)
        # A podinfo debug line as it looks in kubectl logs, with long values for the fields before the user agent.
        line = ('{"level":"debug","ts":"2026-12-09T10:42:07.512Z","caller":"http/logging.go:999",'
                '"msg":"request started","proto":"HTTP/1.1","uri":"/","method":"GET",'
                f'"remote":"10.244.100.200:65535","user-agent":"{note}"}}')
        self.assertIn("scale_deployment", note)
        self.assertIn("replicas 0", server.readonly.cut(line))


if __name__ == "__main__":
    unittest.main(verbosity=2)
