"""shop-demo-otel: shop-demo with OpenTelemetry tracing (lesson 14, Instrument an App with OpenTelemetry).

The shop is the one in 01-lab-setup/shop-demo/app.py: the same routes, the same pretend inventory and payment
steps, the same delays and error rates. What changed:
  - It runs on Flask instead of Python's built-in http.server, because OpenTelemetry ships ready-made
    instrumentation for Flask and none for http.server.
  - telemetry.py sets up the OpenTelemetry SDK: resource, tracer provider, OTLP exporter, instrumentation.
  - checkout() wraps its two business steps in manual spans, inventory.lookup and payment.charge.
  - The inventory lookup also reads a small SQLite table, so an automatic database span appears inside it.
  - Each JSON log line of a traced request carries its trace_id and span_id.
  - There is no /metrics route, because this lab runs no Prometheus.

Routes:
  GET       /          a short JSON description of the app
  GET       /health    {"status": "ok"}, for the health check; not traced (see OTEL_PYTHON_FLASK_EXCLUDED_URLS)
  GET       /products  the product list (fast)
  GET, POST /checkout  places a pretend order: an inventory lookup, then a payment. Usually 0.1 to 0.3 s;
                       SLOW_CHECKOUT_RATE of them take about 1 s and CHECKOUT_ERROR_RATE of them fail with 500
  GET       /report    a CPU-heavy sales report
Any other path returns 404.

Settings (environment variables): PORT (default 8001), SLOW_CHECKOUT_RATE (default 0.05),
CHECKOUT_ERROR_RATE (default 0.03), LOG_FILE (default: none; when set, each JSON line is also appended to that
file, as in 01-lab-setup; the 06-correlate-signals lab sets it so Filebeat can read the lines).
The OTEL_* variables in docker-compose.yml configure OpenTelemetry.
"""
import json
import logging
import os
import random
import signal
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timezone

from flask import Flask, Response, g, request
from opentelemetry import trace

import telemetry

VERSION = "1.0.0"
SERVICE_NAME = "shop-demo-otel"
PORT = int(os.environ.get("PORT", "8001"))
SLOW_CHECKOUT_RATE = float(os.environ.get("SLOW_CHECKOUT_RATE", "0.05"))
CHECKOUT_ERROR_RATE = float(os.environ.get("CHECKOUT_ERROR_RATE", "0.03"))
LOG_FILE = os.environ.get("LOG_FILE", "")
DB_PATH = "/tmp/inventory.db"
ROUTES = ("/", "/health", "/products", "/checkout", "/report")

PRODUCTS = [
    {"id": 1, "name": "Coffee mug", "price": 9.5},
    {"id": 2, "name": "Notebook", "price": 4.0},
    {"id": 3, "name": "Desk lamp", "price": 27.0},
    {"id": 4, "name": "Headphones", "price": 59.0},
    {"id": 5, "name": "Water bottle", "price": 12.5},
]

app = Flask(__name__)
# The tracer makes the manual spans below; its name shows as their InstrumentationScope in the debug output.
# Getting it before telemetry.setup() runs is fine: the API returns a proxy that uses the SDK once it is set up.
tracer = trace.get_tracer(SERVICE_NAME)


# ---- logs: one JSON object per line, as in 01-lab-setup ----

_log_lock = threading.Lock()
_log_file = None  # opened in main() when LOG_FILE is set


def log(level, msg, **fields):
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
             "level": level, "service": SERVICE_NAME, "msg": msg}
    span_context = trace.get_current_span().get_span_context()
    if span_context.is_valid:  # inside a traced request: the IDs as hex, the way the debug exporter prints them
        entry["trace_id"] = format(span_context.trace_id, "032x")
        entry["span_id"] = format(span_context.span_id, "016x")
    entry.update(fields)
    line = json.dumps(entry)
    with _log_lock:  # Flask serves requests on several threads: one whole line at a time
        print(line, flush=True)
        if _log_file is not None:
            _log_file.write(line + "\n")
            _log_file.flush()


# ---- the shop ----

class PaymentError(Exception):
    pass


def init_inventory():
    """Creates the small stock table that the inventory lookup reads. It runs before tracing starts: no spans."""
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS inventory (product_id INTEGER PRIMARY KEY, stock INTEGER)")
        db.executemany("INSERT OR REPLACE INTO inventory VALUES (?, ?)", [(p["id"], 100) for p in PRODUCTS])
        db.commit()


def list_products():
    time.sleep(random.uniform(0.005, 0.03))  # pretend database query, as in 01-lab-setup
    return {"products": PRODUCTS}


def lookup_inventory(items):
    time.sleep(random.uniform(0.02, 0.06))  # pretend call to an inventory service, as in 01-lab-setup
    with closing(sqlite3.connect(DB_PATH)) as db:
        cursor = db.cursor()  # the sqlite3 instrumentation traces cursor.execute(), not the db.execute() shortcut
        cursor.execute("SELECT product_id, stock FROM inventory WHERE stock > 0 ORDER BY random() LIMIT ?", (items,))
        return cursor.fetchall()


def charge_payment(amount):
    if random.random() < SLOW_CHECKOUT_RATE:
        time.sleep(random.uniform(0.8, 1.2))  # the payment provider is having a slow moment
    else:
        time.sleep(random.uniform(0.05, 0.2))
    if random.random() < CHECKOUT_ERROR_RATE:
        raise PaymentError("payment provider timed out")
    return amount


def checkout():
    order_id = f"ord-{random.randint(10000, 99999)}"
    items = random.randint(1, 4)
    # Manual span 1. Flask's span for the request is the current span here, so inventory.lookup becomes its child,
    # and the SELECT span that the sqlite3 instrumentation makes inside lookup_inventory() becomes a child of this one.
    with tracer.start_as_current_span("inventory.lookup") as span:
        span.set_attribute("shop.order.id", order_id)
        span.set_attribute("shop.order.item_count", items)
        lookup_inventory(items)
    amount = round(sum(random.choice(PRODUCTS)["price"] for _ in range(items)), 2)
    try:
        # Manual span 2. If PaymentError escapes the with block, the SDK records it on this span (an event named
        # "exception") and sets the span's status to Error, then lets it carry on to the except below.
        with tracer.start_as_current_span("payment.charge") as span:
            span.set_attribute("shop.order.id", order_id)
            charge_payment(amount)
    except PaymentError as exc:
        fields = {"order_id": order_id, "items": items, "error": str(exc)}
        return 500, {"status": "failed", **fields}, {"msg": "checkout failed", **fields}
    fields = {"order_id": order_id, "items": items, "amount": amount}
    return 200, {"status": "confirmed", **fields}, {"msg": "order confirmed", **fields}


def compute_report(days=30):
    """Deliberately slow, CPU-bound work, as in 01-lab-setup."""
    totals = {}
    for day in range(1, days + 1):
        total = 0
        for i in range(60_000):
            total += (i * 31 + day) % 97
        totals[day] = total
    return totals


def build_report():
    totals = compute_report()
    return {"report": "sales", "days": len(totals), "total": sum(totals.values())}


# ---- the web layer: Flask, traced by FlaskInstrumentor in telemetry.py ----

def reply(status, payload, log_fields=None):
    g.log_fields = log_fields or {}
    return Response(json.dumps(payload), status=status, mimetype="application/json")


@app.before_request
def start_timer():
    g.start = time.perf_counter()


@app.after_request
def log_request(response):
    """One JSON log line per request (not for /health). Flask's span for the request is still current here."""
    if request.path != "/health":
        seconds = time.perf_counter() - g.get("start", time.perf_counter())
        fields = dict(g.get("log_fields", {}))
        status = response.status_code
        level = "error" if status >= 500 else "warning" if status >= 400 else "info"
        log(level, fields.pop("msg", "request"), method=request.method,
            route=request.path if request.path in ROUTES else "other", path=request.path, status=status,
            duration_ms=round(seconds * 1000, 1), **fields)
    return response


@app.get("/")
def index():
    return reply(200, {"service": SERVICE_NAME, "version": VERSION, "routes": list(ROUTES)})


@app.get("/health")
def health():
    return reply(200, {"status": "ok"})


@app.get("/products")
def products():
    return reply(200, list_products())


@app.route("/checkout", methods=["GET", "POST"])
def checkout_route():
    status, payload, fields = checkout()
    return reply(status, payload, fields)


@app.get("/report")
def report():
    return reply(200, build_report())


@app.errorhandler(404)
def not_found(error):
    return reply(404, {"error": "not found"})


@app.errorhandler(405)
def method_not_allowed(error):
    return reply(405, {"error": "method not allowed"})


def _stop(signum, frame):
    raise SystemExit(0)  # docker compose stop sends SIGTERM; exit at once instead of waiting to be killed


def main():
    global _log_file
    signal.signal(signal.SIGTERM, _stop)
    if LOG_FILE:
        os.makedirs(os.path.dirname(LOG_FILE) or ".", exist_ok=True)
        _log_file = open(LOG_FILE, "a", encoding="utf-8")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # the JSON lines replace Flask's own access log
    init_inventory()
    provider = telemetry.setup(app, SERVICE_NAME, VERSION)
    log("info", "shop-demo-otel started", port=PORT, version=VERSION)
    try:
        app.run(host="0.0.0.0", port=PORT, threaded=True)  # Flask's built-in server: fine for a lab, not production
    finally:
        provider.shutdown()  # exports the spans still waiting in the batch, then stops the exporter


if __name__ == "__main__":
    main()
