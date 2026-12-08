#!/usr/bin/env python3
"""A Prometheus MCP server: guarded, read-only queries and a metric list for the lab's Prometheus.

    query_prometheus         an instant query: one value per series, as of now
    query_prometheus_range   a range query over a window of 5 to 180 minutes, at a step the server picks
    prometheus://metrics     a resource: the metrics Prometheus records for checkout, with type, labels and help

agent.py (or the MCP Inspector, `make inspect`) starts this file over stdio. It calls four fixed GET endpoints of
the Prometheus HTTP API, and the model's text only fills the query parameter. PromQL cannot change anything, so the
risk is cost, not writes: every query passes the guards below, and Prometheus stops it after TIMEOUT.
"""
import json
import math
import re
import time
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from typing import Annotated, Any
from urllib.request import urlopen

from pydantic import Field

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

mcp = MCPServer("lab-prometheus", log_level="WARNING")   # no routine log lines in the agent's terminal

PROMETHEUS = "http://127.0.0.1:9090"   # kind publishes it on this machine only
TIMEOUT = "10s"         # the API's timeout parameter: Prometheus stops the query after 10 seconds
HTTP_TIMEOUT = 15       # seconds this server waits, a little longer than TIMEOUT
MAX_MINUTES = 180       # a window, and any range or offset inside the query, covers at most 3 hours
MIN_STEP = 15           # seconds: Prometheus scrapes every 15 s, so a finer step only repeats samples
MAX_POINTS = 60         # points per series in a range result; the server picks the step to stay within it
MAX_SERIES = 10         # more series than this and the tool refuses: aggregate with sum or sum by
MAX_CHARS = 4000        # characters in one result, as for the logs in 03-kubectl-tool
MAX_LIST_CHARS = 8000   # characters in the metric list
SCOPE = '{job="shop-pods"}'   # the metric list covers the checkout pods' series

READ_ONLY = ToolAnnotations(read_only_hint=True)   # a hint for the host; the guards protect Prometheus

Query = Annotated[str, Field(min_length=1, max_length=500, description=(
    "A PromQL expression. Use only metric names and labels from the prometheus://metrics list."))]

EMPTY = ("No series matched. An empty result is not zero: check the metric name and labels against the "
         "prometheus://metrics list. A counter that never counted anything, such as 500 errors, has no series yet.")
UP = "1 if the last scrape of this target worked, 0 if it failed."   # up has no help text of its own

DURATION = re.compile(r"(\d+)(ms|s|m|h|d|w|y)")
SECONDS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "y": 31536000}
STRINGS = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`[^`]*`')   # quoted label values


def prometheus(path, params):
    """GET one fixed Prometheus API endpoint and return its data, or raise an error the model can read."""
    url = f"{PROMETHEUS}{path}?{urllib.parse.urlencode(params)}"
    try:
        with urlopen(url, timeout=HTTP_TIMEOUT) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as error:      # 400 a bad query, 422 it cannot run, 503 it timed out
        try:
            body = json.loads(error.read())
        except ValueError:
            raise ToolError(f"Prometheus answered HTTP {error.code}") from None
    except OSError as error:                     # refused, unreachable or too slow
        raise ToolError(f"no answer from Prometheus at {PROMETHEUS} ({error}): run ../01-lab-setup/check.sh") from None
    if body.get("status") != "success":
        raise ToolError(f"Prometheus refused the query ({body.get('errorType', '?')}): {body.get('error', '')}")
    return body["data"]


def seconds(text):
    """'1h30m' gives 5400. What it cannot read, such as 300 or 5m*2, is refused."""
    parts = DURATION.findall(text)
    if not parts or "".join(n + unit for n, unit in parts) != text:
        raise ToolError(f"could not read the duration {text!r}: write it like 5m or 1h30m")
    return sum(int(n) * SECONDS[unit] for n, unit in parts)


def check_query(query):
    """Refuse a query that reaches back more than MAX_MINUTES or has a subquery step under MIN_STEP.
    A quick text check, not a PromQL parser: Prometheus's timeout is the backstop for what it misses."""
    text = STRINGS.sub('""', query)              # a label value such as "[a-z]+" is not a range
    if "@" in text:
        raise ToolError("the @ modifier is not allowed: use query_prometheus_range with around instead")
    for inside in re.findall(r"\[([^\]]*)\]", text):
        span, _, step = (part.strip() for part in inside.partition(":"))
        if seconds(span) > MAX_MINUTES * 60:
            raise ToolError(f"the range [{inside}] reaches back more than {MAX_MINUTES} minutes")
        if step and seconds(step) < MIN_STEP:
            raise ToolError(f"the subquery step in [{inside}] is finer than {MIN_STEP} seconds")
    for back in re.findall(r"\boffset\s+-?\s*(\w+)", text, re.IGNORECASE):
        if seconds(back) > MAX_MINUTES * 60:
            raise ToolError(f"offset {back} reaches back more than {MAX_MINUTES} minutes")


def window(minutes, around, now=None):
    """Start and end in Unix seconds. around is HH:MM UTC: today, or yesterday if that is later than now.
    The window never ends later than now."""
    now = time.time() if now is None else now
    if not around:
        return now - minutes * 60, now
    hour, minute = (int(part) for part in around.split(":"))
    centre = datetime.fromtimestamp(now, timezone.utc).replace(hour=hour, minute=minute, second=0, microsecond=0)
    middle = centre.timestamp() - (86400 if centre.timestamp() > now else 0)
    return middle - minutes * 30, min(middle + minutes * 30, now)


def step_for(span):
    """The smallest multiple of MIN_STEP giving at most MAX_POINTS points (both ends count)."""
    return max(MIN_STEP, math.ceil(span / (MAX_POINTS - 1) / MIN_STEP) * MIN_STEP)


def number(text):
    """A sample value cut to 4 significant digits: "0.0714285714" becomes "0.07143"."""
    value = float(text)
    if not math.isfinite(value):
        return text                              # NaN, +Inf and -Inf as Prometheus writes them
    return str(round(value)) if abs(value) >= 1000 else f"{value:.4g}"


def clock(stamp, with_date=False):
    """Unix seconds as a UTC time, as the kubectl events show it."""
    return datetime.fromtimestamp(float(stamp), timezone.utc).strftime("%Y-%m-%d %H:%M:%S" if with_date else "%H:%M:%S")


def too_many(series):
    if len(series) > MAX_SERIES:
        raise ToolError(f"more than {MAX_SERIES} series matched, too many to read: wrap the query in sum(...) or "
                        "sum by (label) (...), or add a label filter")


def fit(result):
    """Refuse a result too big for the model's context rather than send part of it."""
    size = len(json.dumps(result))
    if size > MAX_CHARS:
        raise ToolError(f"the result is {size} characters, more than {MAX_CHARS}: aggregate with sum or sum by, "
                        "or ask about a shorter window")
    if not result.get("series", True):
        result["note"] = EMPTY
    return result


@mcp.tool(annotations=READ_ONLY)
def query_prometheus(query: Query) -> dict[str, Any]:
    """Run a PromQL instant query on the lab's Prometheus: one value per series, as of now. Use it for "what is it
    now" questions; a rate over [15m] covers the last 15 minutes. Read-only: it changes nothing."""
    check_query(query)
    data = prometheus("/api/v1/query", {"query": query, "timeout": TIMEOUT, "limit": MAX_SERIES + 1})
    kind = data["resultType"]
    if kind in ("scalar", "string"):
        return fit({"result_type": kind, "value": data["result"][1]})
    if kind == "matrix":
        raise ToolError("this query returns raw samples: wrap it in rate(...) or use query_prometheus_range")
    too_many(data["result"])
    rows = [{"labels": s["metric"], "value": number(s["value"][1]) if "value" in s else "(native histogram)"}
            for s in data["result"]]
    return fit({"result_type": kind, "series": rows})


@mcp.tool(annotations=READ_ONLY)
def query_prometheus_range(
    query: Query,
    minutes: Annotated[int, Field(ge=5, le=MAX_MINUTES, description="How many minutes the window covers, 5 to 180.")] = 30,
    around: Annotated[str, Field(pattern=r"^(([01][0-9]|2[0-3]):[0-5][0-9])?$", description=(
        "A UTC time as HH:MM to centre the window on, such as 10:42. Leave it empty for a window that ends now."))] = "",
) -> dict[str, Any]:
    """Run a PromQL range query on the lab's Prometheus: values over a time window, for questions about change
    over time, such as "what changed at 10:42?". The server picks the step, so each series has at most 60 points.
    Times are UTC. Read-only: it changes nothing."""
    check_query(query)
    start, end = window(minutes, around)
    step = step_for(end - start)
    data = prometheus("/api/v1/query_range", {"query": query, "start": f"{start:.3f}", "end": f"{end:.3f}",
                                              "step": step, "timeout": TIMEOUT, "limit": MAX_SERIES + 1})
    too_many(data["result"])
    rows = [{"labels": s["metric"], "points": [f"{clock(t)} {number(v)}" for t, v in s.get("values", [])]}
            for s in data["result"]]
    return fit({"from": clock(start, True) + " UTC", "to": clock(end, True) + " UTC", "step_seconds": step,
                "series": rows})


def describe(series, metadata):
    """One line per metric family, after a line naming the labels every series shares."""
    families = {}
    for labels in series:
        name = labels["__name__"]
        stem = re.sub(r"_(bucket|sum|count)$", "", name)      # a histogram's parts belong to one family
        if stem != name and (metadata.get(stem) or [{}])[0].get("type") in ("histogram", "summary"):
            name = stem
        families.setdefault(name, []).append({k: v for k, v in labels.items() if k != "__name__"})
    every = [labels for group in families.values() for labels in group]
    common = set.intersection(*(set(labels) for labels in every)) if every else set()
    shared = ", ".join(f'{k}="{every[0][k]}"' if len({labels[k] for labels in every}) == 1 else k
                       for k in sorted(common))
    lines = [f"# Metrics Prometheus records for the checkout pods ({len(families)} metrics)",
             f"Every series has these labels: {shared}. Other labels are listed with each metric."]
    for name in sorted(families):
        info = (metadata.get(name) or metadata.get(name.removesuffix("_total")) or [{}])[0]
        kind = info.get("type") or ("gauge" if name == "up" else "no metadata")
        extra = sorted({k for labels in families[name] for k in labels} - common)
        labels = f"; labels: {', '.join(extra)}" if extra else ""
        lines.append(f"{name} ({kind}{labels}): {info.get('help') or (UP if name == 'up' else '')}".rstrip())
    text, left = "", len(lines)
    for line in lines:
        if len(text) + len(line) > MAX_LIST_CHARS:
            return text + f"[{left} more metrics not listed, to keep this list short]\n"
        text, left = text + line + "\n", left - 1
    return text


@mcp.resource("prometheus://metrics", mime_type="text/plain")
def metric_list() -> str:
    """The metrics Prometheus recorded for the checkout pods in the last 15 minutes: type, labels and help
    text. The app attaches it so the model asks only about metrics that exist."""
    now = time.time()
    series = prometheus("/api/v1/series", {"match[]": SCOPE, "start": f"{now - 900:.3f}", "end": f"{now:.3f}"})
    return describe(series, prometheus("/api/v1/metadata", {}))


if __name__ == "__main__":
    mcp.run()   # stdio: MCP messages on stdin and stdout
