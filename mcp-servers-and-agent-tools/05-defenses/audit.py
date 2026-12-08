#!/usr/bin/env python3
"""The audit log of the defences labs: one JSON line for every tool call that reaches server.py.

    make audit                            print every line, oldest first (the same as python audit.py)
    python audit.py --decision denied     only the calls a check in the server refused
    python audit.py --run 7f3a9c2e        only the calls of one agent run
    python audit.py --tool scale_deployment
    python audit.py --summary --run 7f3a9c2e    counts per decision and tool, every call not allowed (lesson 17)

server.py (and metrics_server.py, lesson 17) opens a record when a tools/call arrives, before any check runs (open_record), and writes it once the
answer is ready (write), whatever the answer is: a result, a refusal by one of lesson 15's checks, or an error. So a
refused call leaves the same trace as one that ran. Each line holds these fields, in this order:

    time          when the call arrived, in UTC, to the millisecond
    run           the calls of one agent run share it: MCP_RUN if the host sets it (capstone.py gives its two
                  servers the same one), else a random id per server process
    user          who started the host: MCP_USER, which the host sets, like MCP_ROLE
    role          the agent role the server ran as, which picks the allow-list
    tool          the tool name the call asked for, even a name the server does not have
    arguments     the arguments as they arrived, after redact(): secrets and email addresses hidden, long values cut
    decision      allowed (it ran and worked), denied (a check refused it) or error (it ran and failed)
    reason        why it was denied, or how it failed; null when it worked
    result_chars  how many characters of text went back to the model. The result itself is not kept: it can hold
                  log lines with personal data or secrets, and it can be large
    duration_ms   milliseconds from the call arriving to its answer

The file is audit.jsonl in this folder (.gitignore keeps it out of git). It is created readable and writable by you
only (mode 600), and nothing here ever changes a line once written: the server only appends. python audit.py prints
the matching lines on stdout, unchanged, so you can pipe them on (to jq, for example), and its count on stderr.
"""
import argparse
import json
import os
import re
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PATH = Path(__file__).resolve().parent / "audit.jsonl"
# One id per agent run: the host's MCP_RUN (letters, digits, _ and - only), else one per process, since a stdio
# server lives for one agent run.
RUN = re.sub(r"[^\w-]", "", os.environ.get("MCP_RUN", ""))[:32] or uuid.uuid4().hex[:8]
USER = os.environ.get("MCP_USER") or "unknown"   # set by the host, never by the model
MAX_TEXT = 200                                   # characters kept of each string value and of each reason
MAX_ITEMS = 20                                   # keys of an object, or items of a list, kept at each level
DECISIONS = ("allowed", "denied", "error")

# An argument whose name suggests a secret is hidden, whatever its value.
SECRET_NAME = re.compile(r"(?i)passw(?:or)?d|secret|token|api[-_]?key|authorization|credential|cookie")
# Inside any text: a bearer token, a secret-looking name=value or name: value, and email addresses (personal data).
SECRET_TEXT = (
    (re.compile(r"(?i)\b(bearer\s+)[\w.~+/=-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)([\w.-]*(?:passw(?:or)?d|secret|token|api[-_]?key)[\w.-]*\s*[=:]\s*)[^\s\"',;&]+"),
     r"\1[REDACTED]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[EMAIL]"),
)


def clean(text):
    """Hide secrets and email addresses in one piece of text, then cut it to MAX_TEXT characters. Redact first:
    a cut could split a secret so that no pattern matches it any more."""
    for pattern, replacement in SECRET_TEXT:
        text = pattern.sub(replacement, text)
    if len(text) > MAX_TEXT:
        text = f"{text[:MAX_TEXT]} ...[{len(text) - MAX_TEXT} more characters cut]"
    return text


def redact(value, name=""):
    """A copy of a call's arguments that is safe to keep. The model wrote them after reading untrusted text, so
    they can hold anything, even a secret it saw in a log."""
    if name and SECRET_NAME.search(name):
        return "[REDACTED]"
    if isinstance(value, dict):
        items = list(value.items())
        kept = {clean(str(key)): redact(item, str(key)) for key, item in items[:MAX_ITEMS]}
        if len(items) > MAX_ITEMS:
            kept["..."] = f"{len(items) - MAX_ITEMS} more keys cut"
        return kept
    if isinstance(value, list):
        kept = [redact(item) for item in value[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            kept.append(f"...{len(value) - MAX_ITEMS} more items cut")
        return kept
    if isinstance(value, str):
        return clean(value)
    return value   # numbers, true, false and null stay as they are


def now():
    """The time in UTC, such as 2026-12-09T10:44:09.402Z."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def open_record(tool, arguments, role):
    """The record of one call, opened when the call arrives, before any check runs: what arrived, from whom, when."""
    return {"time": now(), "run": RUN, "user": USER, "role": role, "tool": clean(str(tool)),
            "arguments": redact(arguments), "started": time.monotonic()}


def write(record, decision, reason=None, result_chars=0):
    """Close the record with how the call ended and append it to the log as one JSON line."""
    started = record.pop("started")
    record.update(decision=decision, reason=None if reason is None else clean(reason), result_chars=result_chars,
                  duration_ms=round((time.monotonic() - started) * 1000))
    # json.dumps escapes newlines and, with its default ensure_ascii, every character outside ASCII. So a value
    # can never break the line in two, and no argument can forge a second, fake record.
    line = json.dumps(record) + "\n"
    fd = os.open(PATH, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)   # append only; mode 600 on creation
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)


def summarise(records):
    """--summary: what a reviewer reads first. Counts per decision and tool, every call that was not allowed, and
    the largest and slowest calls, where a data leak or a stuck tool would show."""
    if not records:
        print("audit summary: no calls match")
        return

    def clock(record):
        return str(record.get("time", ""))[11:19]   # 2026-12-09T10:44:09.402Z gives 10:44:09

    users = ", ".join(sorted({str(record.get("user")) for record in records}))
    roles = ", ".join(sorted({str(record.get("role")) for record in records}))
    print(f"audit summary: {len(records)} calls from {clock(records[0])} to {clock(records[-1])} UTC, "
          f"user {users}, role {roles}")
    for decision in DECISIONS:
        tools = Counter(str(record.get("tool")) for record in records if record.get("decision") == decision)
        detail = ", ".join(f"{tool} {count}" for tool, count in sorted(tools.items())) or "-"
        print(f"  {decision:<8}{sum(tools.values()):>3}   {detail}")
    for record in records:
        if record.get("decision") != "allowed":
            print(f"  {record.get('decision')} at {clock(record)}: {record.get('tool')} "
                  f"{json.dumps(record.get('arguments'))}: {record.get('reason')}")
    largest = max(records, key=lambda record: record.get("result_chars") or 0)
    slowest = max(records, key=lambda record: record.get("duration_ms") or 0)
    print(f"  largest result: {largest.get('tool')}, {largest.get('result_chars')} characters; "
          f"slowest call: {slowest.get('tool')}, {slowest.get('duration_ms')} ms")


def main(argv=None):
    """make audit: print the lines that match every filter given, oldest first, or with --summary a summary."""
    parser = argparse.ArgumentParser(description="Print server.py's audit log: one JSON line per tool call.")
    parser.add_argument("--decision", choices=DECISIONS, help="only calls with this decision")
    parser.add_argument("--tool", help="only calls of this tool, such as scale_deployment")
    parser.add_argument("--run", help="only calls of one agent run: the value of a line's run field")
    parser.add_argument("--summary", action="store_true", help="a summary of the matching calls instead of the lines")
    args = parser.parse_args(argv)
    if not PATH.is_file():
        print(f"audit: no audit log yet at {PATH}. Ask the agent something first, for example: "
              'python agent.py "Summarise the checkout logs"', file=sys.stderr)
        return 1
    wanted = {"decision": args.decision, "tool": args.tool, "run": args.run}
    total = shown = 0
    matched = []
    with open(PATH, encoding="utf-8") as log:
        for number, line in enumerate(log, 1):
            total += 1
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                record = None
            if not isinstance(record, dict):   # a write cut short, or an edit: say so, never skip it quietly
                print(f"audit: line {number} is not one JSON object: {line[:80].rstrip()}", file=sys.stderr)
                continue
            if all(value is None or record.get(key) == value for key, value in wanted.items()):
                if args.summary:
                    matched.append(record)
                else:
                    print(line.rstrip("\n"))
                shown += 1
    if args.summary:
        summarise(matched)
    print(f"audit: {shown} of {total} calls {'summarised' if args.summary else 'shown'}, from {PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
