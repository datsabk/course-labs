#!/usr/bin/env python3
"""Automated tests for server.py: they call its tools and its resource the way a host does, with no model and
no Prometheus.

    make test        or, with ../.venv active:        python -m unittest -v

Client(server.mcp) connects to the server in memory. FakePrometheus stands in for the Prometheus HTTP API: it
records every URL the server asks for and plays back the JSON a test chooses. The tests check the fixed endpoints
and parameters, that the guards stop a query before Prometheus sees it, and that results stay small.
"""
import io
import json
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from unittest import mock

import anyio

from mcp import Client
from mcp.types import TextContent, TextResourceContents

import server

WAIT = 10   # seconds: a call that takes longer than this fails the test instead of hanging it


class FakePrometheus:
    """Replaces urlopen in server.py: records each URL and answers with the next canned JSON body."""

    def __init__(self, *bodies, status=200):
        self.bodies, self.status, self.urls = list(bodies), status, []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        body = io.BytesIO(json.dumps(self.bodies.pop(0)).encode("utf-8"))
        if self.status != 200:
            raise urllib.error.HTTPError(url, self.status, "error", None, body)
        return body

    def request(self, n=0):
        """The path and the parameters of the n-th request."""
        parts = urllib.parse.urlsplit(self.urls[n])
        return parts.path, dict(urllib.parse.parse_qsl(parts.query))


def vector(*values):
    return {"status": "success", "data": {"resultType": "vector", "result": [
        {"metric": {"pod": f"checkout-{n}"}, "value": [1765190000.0, v]} for n, v in enumerate(values)]}}


def matrix(series=1, points=3):
    return {"status": "success", "data": {"resultType": "matrix", "result": [
        {"metric": {"pod": f"checkout-{n}"}, "values": [[1765190000 + 45 * p, "0.0714285714"] for p in range(points)]}
        for n in range(series)]}}


def text_of(result):
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))


class Calls(unittest.IsolatedAsyncioTestCase):
    async def call(self, fake, name, arguments):
        with mock.patch("server.urlopen", fake), anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                return await client.call_tool(name, arguments)


class SchemaTests(unittest.IsolatedAsyncioTestCase):
    async def test_offers_two_read_only_tools_and_the_metric_list(self):
        with anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                uris = [str(r.uri) for r in (await client.list_resources()).resources]
        self.assertEqual(sorted(tools), ["query_prometheus", "query_prometheus_range"])
        self.assertTrue(all(tool.annotations.read_only_hint for tool in tools.values()))
        self.assertEqual(uris, ["prometheus://metrics"])
        inputs = tools["query_prometheus_range"].input_schema["properties"]
        self.assertEqual((inputs["minutes"]["minimum"], inputs["minutes"]["maximum"]), (5, 180))
        self.assertEqual(inputs["query"]["maxLength"], 500)


class QueryTests(Calls):
    async def test_instant_query_uses_the_fixed_endpoint_with_a_timeout_and_a_limit(self):
        fake = FakePrometheus(vector("0.0714285714"))
        result = await self.call(fake, "query_prometheus", {"query": "sum(rate(http_requests_total[15m]))"})
        self.assertFalse(result.is_error, text_of(result))
        path, params = fake.request()
        self.assertEqual(path, "/api/v1/query")
        self.assertEqual((params["timeout"], params["limit"]), ("10s", "11"))
        self.assertEqual(result.structured_content["series"][0]["value"], "0.07143")

    async def test_the_server_picks_a_step_that_keeps_60_points_or_fewer(self):
        fake = FakePrometheus(matrix())
        result = await self.call(fake, "query_prometheus_range", {"query": "up", "minutes": 180})
        self.assertFalse(result.is_error, text_of(result))
        path, params = fake.request()
        span, step = float(params["end"]) - float(params["start"]), int(params["step"])
        self.assertEqual(path, "/api/v1/query_range")
        self.assertEqual(step % 15, 0)
        self.assertLessEqual(span / step + 1, server.MAX_POINTS)

    async def test_a_window_longer_than_three_hours_never_reaches_prometheus(self):
        fake = FakePrometheus()
        result = await self.call(fake, "query_prometheus_range", {"query": "up", "minutes": 1440})
        self.assertTrue(result.is_error)
        self.assertEqual(fake.urls, [])

    async def test_a_long_range_inside_the_query_is_refused(self):
        for query in ("rate(http_requests_total[30d])", "up offset 1w", "max_over_time(up[1h:1s])",
                      "up @ 1765190000", "rate(up[5m*2])"):
            fake = FakePrometheus()
            result = await self.call(fake, "query_prometheus", {"query": query})
            self.assertTrue(result.is_error, query)
            self.assertEqual(fake.urls, [], query)

    async def test_brackets_inside_a_label_value_are_not_a_range(self):
        fake = FakePrometheus(vector("1"))
        result = await self.call(fake, "query_prometheus", {"query": 'up{pod=~"checkout-[a-z0-9]+"}'})
        self.assertFalse(result.is_error, text_of(result))

    async def test_too_many_series_are_refused(self):
        fake = FakePrometheus(vector(*["1"] * 11))
        result = await self.call(fake, "query_prometheus", {"query": "up"})
        self.assertTrue(result.is_error)
        self.assertIn("sum by", text_of(result))

    async def test_a_result_too_big_for_the_context_is_refused(self):
        fake = FakePrometheus(matrix(series=10, points=60))
        result = await self.call(fake, "query_prometheus_range", {"query": "up"})
        self.assertTrue(result.is_error)
        self.assertIn("characters", text_of(result))

    async def test_an_empty_result_says_it_is_not_zero(self):
        result = await self.call(FakePrometheus(vector()), "query_prometheus", {"query": "http_errors_total"})
        self.assertEqual(result.structured_content["series"], [])
        self.assertIn("not zero", result.structured_content["note"])

    async def test_a_prometheus_error_reaches_the_model(self):
        body = {"status": "error", "errorType": "bad_data", "error": "1:6: parse error: unclosed left parenthesis"}
        result = await self.call(FakePrometheus(body, status=400), "query_prometheus", {"query": "rate(up"})
        self.assertTrue(result.is_error)
        self.assertIn("parse error", text_of(result))


class WindowTests(unittest.TestCase):
    def test_around_centres_the_window_on_a_utc_time_today(self):
        now = datetime(2026, 12, 8, 10, 55, tzinfo=timezone.utc).timestamp()
        start, end = server.window(20, "10:42", now)
        self.assertEqual(server.clock(start), "10:32:00")
        self.assertEqual(server.clock(end), "10:52:00")

    def test_a_time_later_than_now_means_yesterday_and_the_end_stops_at_now(self):
        now = datetime(2026, 12, 8, 10, 55, tzinfo=timezone.utc).timestamp()
        start, end = server.window(30, "23:50", now)
        self.assertEqual(server.clock(start, True), "2026-12-07 23:35:00")
        self.assertEqual(server.window(30, "10:50", now)[1], now)


class MetricListTests(Calls):
    async def test_the_list_names_each_metric_once_with_its_type_and_labels(self):
        base = {"job": "shop-pods", "app": "checkout", "pod": "checkout-a"}
        series = {"status": "success", "data": [
            {"__name__": "http_requests_total", "status": "200", **base},
            {"__name__": "http_request_duration_seconds_bucket", "le": "0.1", "path": "root", **base},
            {"__name__": "http_request_duration_seconds_count", "path": "root", **base},
            {"__name__": "up", **base, "pod": "checkout-b"}]}
        metadata = {"status": "success", "data": {
            "http_requests_total": [{"type": "counter", "help": "The total number of HTTP requests.", "unit": ""}],
            "http_request_duration_seconds": [{"type": "histogram", "help": "Seconds spent serving HTTP requests.", "unit": ""}]}}
        with mock.patch("server.urlopen", FakePrometheus(series, metadata)), anyio.fail_after(WAIT):
            async with Client(server.mcp) as client:
                contents = (await client.read_resource("prometheus://metrics")).contents
        text = "".join(c.text for c in contents if isinstance(c, TextResourceContents))
        self.assertIn('app="checkout", job="shop-pods", pod.', text)
        self.assertIn("http_requests_total (counter; labels: status): The total number of HTTP requests.", text)
        self.assertIn("http_request_duration_seconds (histogram; labels: le, path)", text)
        self.assertIn("up (gauge): 1 if the last scrape", text)
        self.assertNotIn("_bucket", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
