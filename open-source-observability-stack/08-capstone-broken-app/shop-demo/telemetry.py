"""Traces, metrics and profiles for shop-demo 1.1.0 in the 08-capstone-broken-app lab. app.py calls setup() once.

The same three set-ups as the earlier labs, in one file:
  - Traces (lesson 14): a resource with service.name and service.version, a tracer provider, a BatchSpanProcessor
    and an OTLP exporter. OTLPSpanExporter() reads OTEL_EXPORTER_OTLP_ENDPOINT, which docker-compose.yml sets to
    the Collector. FlaskInstrumentor makes one server span per request, except for the URLs in
    OTEL_PYTHON_FLASK_EXCLUDED_URLS (here /health).
  - Metrics (lesson 19, without exemplars): http_requests_total{method, route, status} and the histogram
    http_request_duration_seconds{method, route}, with the names, labels and bucket bounds of 01-lab-setup.
    prometheus_client serves them on METRICS_PORT (default 9464) on its own thread, together with its default
    process_* metrics such as process_start_time_seconds, which the Deploys annotation of lesson 10 reads.
  - Profiles (lesson 20): the Pyroscope SDK samples the running Python stack 100 times a second and pushes a CPU
    profile to PYROSCOPE_SERVER_ADDRESS every 10 seconds, as application shop-demo with a version tag.
"""
import os

import pyroscope
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram, disable_created_metrics, start_http_server

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)  # the le bounds of 01-lab-setup; +Inf is added

disable_created_metrics()  # skip the extra *_created series that this lab never queries
REQUESTS = Counter("http_requests_total", "Total HTTP requests handled, by method, route and status code.",
                   ["method", "route", "status"])
DURATION = Histogram("http_request_duration_seconds", "Time spent handling HTTP requests, in seconds.",
                     ["method", "route"], buckets=BUCKETS)


def setup(app, service_name, version):
    """Turns on all three signals and returns the tracer provider (app.py shuts it down on exit)."""
    resource = Resource.create({"service.name": service_name, "service.version": version})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    FlaskInstrumentor().instrument_app(app)

    start_http_server(int(os.environ.get("METRICS_PORT", "9464")))  # GET http://shop-demo:9464/metrics

    pyroscope.configure(
        application_name=service_name,  # the Service you pick in Pyroscope's UI
        server_address=os.environ.get("PYROSCOPE_SERVER_ADDRESS", "http://pyroscope:4040"),
        sample_rate=100,                # stack samples per second (the SDK's default)
        tags={"version": version},      # compare releases by this label
    )
    return provider
