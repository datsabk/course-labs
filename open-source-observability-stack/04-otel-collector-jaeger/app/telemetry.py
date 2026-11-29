"""OpenTelemetry setup for shop-demo-otel (lesson 14). app.py calls setup() once, before the first request.

setup() does four things:
  1. A resource describes the app: service.name and service.version are attached to every span it sends.
  2. A tracer provider, the SDK object that creates spans, becomes the global one, so trace.get_tracer() uses it.
  3. A BatchSpanProcessor queues finished spans and hands them to an OTLP exporter in batches: by default every
     5 seconds, at most 512 spans per batch. OTLPSpanExporter() with no arguments reads OTEL_EXPORTER_OTLP_ENDPOINT,
     which docker-compose.yml sets to http://otel-collector:4317. "http://" means plain gRPC without TLS. Without
     the variable, the exporter would try localhost:4317, which inside a container is the app itself.
  4. Instrumentation libraries create spans for you: Flask makes one SERVER span per request, and sqlite3 makes
     one CLIENT span per query.
"""
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.sqlite3 import SQLite3Instrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def setup(app, service_name, version):
    """Turns tracing on for the Flask app and returns the tracer provider (app.py shuts it down on exit)."""
    resource = Resource.create({"service.name": service_name, "service.version": version})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

    FlaskInstrumentor().instrument_app(app)  # skips URLs that match OTEL_PYTHON_FLASK_EXCLUDED_URLS
    SQLite3Instrumentor().instrument()       # wraps sqlite3.connect(), so connections made from now on are traced
    return provider
