#!/usr/bin/env python3
"""Lesson 17: the Prometheus tools of 04-prometheus-tool behind this folder's defences and audit log.

    query_prometheus, query_prometheus_range    loaded from ../04-prometheus-tool/server.py, unchanged

capstone.py starts this server, lab-metrics, next to server.py (lab-ops) and gives both the same MCP_ROLE, MCP_USER
and MCP_RUN, so both write to the same audit.jsonl and one investigation reads as one run. Every tools/call passes
the checks of server.py, in the same order, with this server's own allow-list:

    1. allow-list    the tools the role may call on this server. Both roles may query: PromQL can only read
    2. input checks  no argument the schema does not list, at most 1,000 characters of arguments, lesson 13's query
                     guards (at most 180 minutes back, no subquery step under 15 seconds, no @), then the SDK checks
                     each value against the schema before the tool's code runs
    3. approval      not needed: no tool here changes anything
    4. the backstop  Prometheus itself: the query timeout of 10 seconds, and four fixed GET endpoints that only read

A refusal by a check is recorded as denied; a query Prometheus rejects or cannot answer is recorded as error.
"""
import json
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

import audit           # audit.py in this folder: the same audit log as server.py
import server as ops   # server.py in this folder: its role, refuse(), outcome(), load() and argument cap

HERE = Path(__file__).resolve().parent

# Lesson 13's server, with its tools, its guards and its Prometheus helper. Nothing in it changes.
prom = ops.load(HERE.parent / "04-prometheus-tool" / "server.py", "prometheus_server")

# Layer 1 for this server. A role that is not here gets an empty list, so nothing runs.
QUERIES = frozenset({"query_prometheus", "query_prometheus_range"})
ALLOW_LISTS = {
    "investigator": QUERIES,
    "operator": QUERIES,
}


class AuditedMetrics(MCPServer):
    """An MCPServer that checks layers 1 and 2 on every tools/call and writes one audit line for it."""

    async def call_tool(self, name: str, arguments: dict[str, Any], context=None):
        record = audit.open_record(name, arguments, ops.ROLE)   # before any check, as in server.py
        try:
            await self.check(name, arguments)
            result = await super().call_tool(name, arguments, context)
        except Exception as error:   # a refusal, or a query that ran and failed
            audit.write(record, *ops.outcome(error), result_chars=len(str(error)))
            raise
        if isinstance(result, CallToolResult):
            text = "\n".join(block.text for block in result.content if isinstance(block, TextContent))
            audit.write(record, "error" if result.is_error else "allowed",
                        text if result.is_error else None, len(text))
        return result

    async def check(self, name, arguments):
        """Layers 1 and 2. Each refusal raises server.py's Refused, which the audit log records as denied."""
        allowed = ALLOW_LISTS.get(ops.ROLE, frozenset())
        if name not in allowed:
            ops.refuse(name, f"not on the allow-list of role {ops.ROLE}",
                       f". Tools this role may call on this server: {', '.join(sorted(allowed)) or 'none'}")
        schemas = {tool.name: tool.input_schema for tool in await self.list_tools()}
        known = set((schemas.get(name) or {}).get("properties", {}))
        unknown = sorted(set(arguments) - known)
        if unknown:
            ops.refuse(name, f"no argument called {', '.join(unknown)}", f". Its arguments: {', '.join(sorted(known))}")
        size = len(json.dumps(arguments))
        if size > ops.MAX_ARGUMENT_CHARS:
            ops.refuse(name, f"its arguments are {size} characters, more than {ops.MAX_ARGUMENT_CHARS}")
        try:   # lesson 13's guards, run here too so that a query they refuse counts as denied, not as error
            prom.check_query(str(arguments.get("query", "")))
        except ToolError as error:
            ops.refuse(name, str(error))


mcp = AuditedMetrics("lab-metrics", log_level="WARNING")   # WARNING: no routine log lines in the agent's terminal
for tool in (prom.query_prometheus, prom.query_prometheus_range):
    mcp.add_tool(tool, annotations=prom.READ_ONLY)


if __name__ == "__main__":
    mcp.run()   # no argument: the stdio transport, MCP messages on stdin and stdout
