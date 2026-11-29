"""shop-demo-otel with Prometheus metrics, for the 06-correlate-signals lab (lesson 19).

This file runs lesson 14's traced shop unchanged: docker-compose.yml mounts ../04-otel-collector-jaeger/app
read-only at /shop and puts that folder on PYTHONPATH, so "import app" loads its app.py. Before the shop starts,
this file adds the metrics the correlation lesson needs:
  - A Prometheus endpoint on its own port, METRICS_PORT (default 9464), served by prometheus_client on a
    separate thread, so that scrapes are neither traced nor logged.
  - http_requests_total{method, route, status}: a counter, with the same name and labels as 01-lab-setup.
  - http_request_duration_seconds{method, route}: a histogram with 01-lab-setup's bucket bounds. Every
    observation passes the request's trace_id as an exemplar; each bucket keeps the latest one it was given.
Exemplars exist only in the OpenMetrics format. prometheus_client answers in OpenMetrics when the Accept header
asks for application/openmetrics-text, which Prometheus 3 does by default, and in the classic text format
(without exemplars) otherwise. To see them yourself:
  curl -s -H 'Accept: application/openmetrics-text' localhost:9464/metrics | grep trace_id
"""
import os
import time

from flask import g, request
from opentelemetry import trace
from prometheus_client import Counter, Histogram, disable_created_metrics, start_http_server

import app as shop  # /shop/app.py from lesson 14: the Flask app, its ROUTES and main()

METRICS_PORT = int(os.environ.get("METRICS_PORT", "9464"))
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)  # the le bounds of 01-lab-setup; +Inf is added

disable_created_metrics()  # skip the extra *_created series (start times) that this lab never queries
REQUESTS = Counter("http_requests_total", "Total HTTP requests handled, by method, route and status code.",
                   ["method", "route", "status"])
DURATION = Histogram("http_request_duration_seconds", "Time spent handling HTTP requests, in seconds.",
                     ["method", "route"], buckets=BUCKETS)


@shop.app.after_request
def record_metrics(response):
    """Counts and times each request. Flask's span for the request is still the current span here."""
    if request.path == "/health":
        return response  # the health check is not traced (OTEL_PYTHON_FLASK_EXCLUDED_URLS), so not counted either
    route = request.path if request.path in shop.ROUTES else "other"  # a fixed set of label values
    seconds = time.perf_counter() - g.get("start", time.perf_counter())  # g.start: set by app.py before the request
    REQUESTS.labels(request.method, route, str(response.status_code)).inc()
    span_context = trace.get_current_span().get_span_context()
    # The same 32-character hex form as the trace_id in app.py's log lines, so one string links all three signals.
    exemplar = {"trace_id": format(span_context.trace_id, "032x")} if span_context.is_valid else None
    DURATION.labels(request.method, route).observe(seconds, exemplar=exemplar)
    return response


if __name__ == "__main__":
    start_http_server(METRICS_PORT)  # GET http://<host>:9464/metrics, on a background thread
    shop.main()  # lesson 14's start-up: tracing, the log line "shop-demo-otel started", then Flask on PORT
