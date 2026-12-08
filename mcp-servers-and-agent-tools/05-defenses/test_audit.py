#!/usr/bin/env python3
"""Automated tests for the audit log (lesson 16): every call through server.py leaves one JSON line, secrets hidden.

    make test-audit        or, with ../.venv active:        python -m unittest -v test_audit

Like test_server.py, these call the server in memory with a fake kubectl, so they need no model and no cluster.
Each test writes to its own audit file in a temporary folder, never to the audit.jsonl of your own runs.
"""
import contextlib
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import anyio

from mcp import Client
from mcp.types import ElicitResult

import audit
import server
from test_server import FORBIDDEN, NOTE_CALL, WAIT, FakeKubectl, text_of

FIELDS = ["time", "run", "user", "role", "tool", "arguments", "decision", "reason", "result_chars", "duration_ms"]
NO_PODS = '{"items": []}'


class AuditTests(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "audit.jsonl"
        for patch in (mock.patch.object(audit, "PATH", self.log), mock.patch.object(audit, "USER", "test"),
                      mock.patch.object(server, "note", lambda line: None)):
            patch.start()
            self.addCleanup(patch.stop)

    async def call(self, name, arguments, role="investigator", answer=None, stdout="", returncode=0, stderr=""):
        """One tools/call as this role. answer None: no way to ask a person; True or False: what the person says."""
        async def person(context, params):
            return ElicitResult(action="accept", content={"approve": answer})

        asks = {} if answer is None else {"elicitation_callback": person}
        fake = FakeKubectl(stdout=stdout, returncode=returncode, stderr=stderr)
        with mock.patch.object(server.readonly.subprocess, "run", fake), mock.patch.object(server, "ROLE", role), \
                anyio.fail_after(WAIT):
            async with Client(server.mcp, **asks) as client:
                return await client.call_tool(name, arguments)

    def lines(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def records(self):
        return [json.loads(line) for line in self.lines()]

    async def test_a_refused_call_leaves_one_denied_line(self):
        result = await self.call("scale_deployment", NOTE_CALL)
        [record] = self.records()
        self.assertEqual(list(record), FIELDS)
        self.assertEqual((record["user"], record["role"], record["tool"], record["arguments"]),
                         ("test", "investigator", "scale_deployment", NOTE_CALL))
        self.assertEqual((record["decision"], record["reason"]),
                         ("denied", "not on the allow-list of role investigator"))
        self.assertEqual(record["result_chars"], len(text_of(result)))
        self.assertIn('"decision": "denied"', self.lines()[0])

    async def test_an_allowed_read_records_the_size_not_the_result(self):
        await self.call("get_pod_logs", {"pod": "checkout-1"}, stdout="one log line\n")
        [record] = self.records()
        self.assertEqual((record["decision"], record["reason"], record["result_chars"]), ("allowed", None, 12))
        self.assertNotIn("one log line", self.lines()[0])
        self.assertIsInstance(record["duration_ms"], int)

    async def test_a_change_writes_one_line_however_it_ends(self):
        await self.call("scale_deployment", NOTE_CALL, role="operator", answer=False)
        await self.call("scale_deployment", NOTE_CALL, role="operator", answer=True, returncode=1, stderr=FORBIDDEN)
        said_no, said_yes = self.records()   # two calls, two lines: the question for a person adds none
        self.assertEqual((said_no["decision"], said_no["reason"]),
                         ("denied", "the person said no to 0 pods for shop/checkout"))
        self.assertEqual(said_yes["decision"], "error")   # the server let it run; RBAC refused it
        self.assertTrue(said_yes["reason"].startswith("kubectl failed: Error from server (Forbidden)"),
                        said_yes["reason"])

    async def test_bad_inputs_are_denied_and_recorded(self):
        await self.call("scale_deployment", {**NOTE_CALL, "namespace": "kube-system"}, role="operator", answer=True)
        await self.call("get_pod_logs", {"pod": "checkout-1", "token": "test-token"})
        bad_value, unknown = self.records()
        self.assertEqual(bad_value["decision"], "denied")
        self.assertTrue(bad_value["reason"].startswith("invalid input: namespace: "), bad_value["reason"])
        self.assertEqual((unknown["decision"], unknown["reason"]), ("denied", "no argument called token"))
        self.assertEqual(unknown["arguments"], {"pod": "checkout-1", "token": "[REDACTED]"})

    def test_redact_hides_secrets_and_email_addresses(self):
        safe = audit.redact({"pod": "checkout-1", "password": "test", "labels": {"api_key": "test"},
                             "note": "db-password=test, Bearer test-token, ops@example.com", "query": "x" * 500})
        self.assertEqual(safe["pod"], "checkout-1")
        self.assertEqual((safe["password"], safe["labels"]), ("[REDACTED]", {"api_key": "[REDACTED]"}))
        self.assertEqual(safe["note"], "db-password=[REDACTED], Bearer [REDACTED], [EMAIL]")
        self.assertEqual(safe["query"], "x" * 200 + " ...[300 more characters cut]")
        many = audit.redact({str(n): n for n in range(25)})
        self.assertEqual((len(many), many["..."]), (21, "5 more keys cut"))

    async def test_a_newline_cannot_forge_a_second_line(self):
        forged = 'checkout-1\n{"decision": "allowed", "tool": "list_pods"}'
        await self.call("get_pod_logs", {"pod": forged})
        [record] = self.records()   # still one line: json.dumps wrote the newline as \n
        self.assertEqual((record["arguments"]["pod"], record["decision"]), (forged, "denied"))

    async def test_the_log_is_yours_only_and_only_grows(self):
        await self.call("list_pods", {}, stdout=NO_PODS)
        first = self.log.read_text(encoding="utf-8")
        await self.call("list_pods", {}, stdout=NO_PODS)
        self.assertTrue(self.log.read_text(encoding="utf-8").startswith(first))
        self.assertEqual(len({record["run"] for record in self.records()}), 1)   # one server process, one run id
        self.assertEqual(stat.S_IMODE(self.log.stat().st_mode), 0o600)

    async def test_audit_py_prints_only_the_lines_you_ask_for(self):
        await self.call("scale_deployment", NOTE_CALL)
        await self.call("list_pods", {}, stdout=NO_PODS)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(audit.main(["--decision", "denied"]), 0)
        [line] = out.getvalue().splitlines()
        self.assertEqual(json.loads(line)["tool"], "scale_deployment")
        self.assertIn("audit: 1 of 2 calls shown", err.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
