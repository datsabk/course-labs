"""Lab 14: the observability helpers that traced_ask.py imports. Standard library only, unless you use --otel.

RequestTrace follows one request. span() times one step of it, such as retrieve or generate, and write() appends
the whole request to the log as one JSON line: the fields you pass, plus the time, the request id, the spans and
the latency. A span here is a name, a start (milliseconds after the request began) and a duration.

otel_tracer() is the optional upgrade. With it, every span() is also an OpenTelemetry span, a child of one root span
per request, and the SDK sends them as OTLP over HTTP to Jaeger (docker-compose.yml in this folder). The request id
then becomes the trace id, so one id finds both the log line and the trace.
"""
import json
import sys
import time
import uuid
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone

SERVICE_NAME = "handbook-assistant"   # the service.name that Jaeger lists under Service


def _ms(seconds):
    return round(seconds * 1000, 1)


class RequestTrace:
    """One request: its id, its timed spans and, once it is done, its latency."""

    def __init__(self, tracer=None):
        self.request_id = uuid.uuid4().hex   # 32 random hex characters, new for every request
        self.tracer = tracer                 # an OpenTelemetry tracer, or None
        self.ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds")   # when it started, in UTC
        self.started = time.perf_counter()   # Python's clock for measuring intervals
        self.spans = []
        self.latency_ms = None

    @contextmanager
    def request(self, attributes=None):
        """The whole request. Sets latency_ms at the end; with OpenTelemetry on, it is also the root span."""
        try:
            if self.tracer is None:
                yield
                return
            with self.tracer.start_as_current_span("ask", attributes=attributes) as root:
                self.request_id = format(root.get_span_context().trace_id, "032x")   # the trace id, in hex
                yield
        finally:
            self.latency_ms = _ms(time.perf_counter() - self.started)

    @contextmanager
    def span(self, name, attributes=None):
        """Time one step. The span is recorded even if the step fails, so you see how far the request got."""
        start = time.perf_counter()
        otel = self.tracer.start_as_current_span(name, attributes=attributes) if self.tracer else nullcontext()
        try:
            with otel as otel_span:
                yield otel_span              # the OpenTelemetry span, or None without --otel
        finally:
            self.spans.append({"name": name, "start_ms": _ms(start - self.started),
                               "duration_ms": _ms(time.perf_counter() - start)})

    def write(self, path, fields):
        """Append one JSON line to path and return it as a dict. Creates the folder if needed."""
        latency = self.latency_ms if self.latency_ms is not None else _ms(time.perf_counter() - self.started)
        record = {"ts": self.ts, "request_id": self.request_id, **fields,
                  "spans": self.spans, "latency_ms": latency}
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:   # "a" appends: earlier lines stay
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record


def otel_tracer(endpoint):
    """The optional upgrade: an OpenTelemetry tracer whose spans go to endpoint as OTLP over HTTP.

    Returns (tracer, provider). Call provider.shutdown() before the script ends: BatchSpanProcessor sends spans in
    batches, and shutdown() sends the ones still waiting.
    """
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        sys.exit("Error: --otel needs the OpenTelemetry packages. Run: pip install -r requirements-otel.txt")
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    return trace.get_tracer("traced_ask"), provider
