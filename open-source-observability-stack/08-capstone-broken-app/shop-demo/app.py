"""shop-demo 1.1.0: the release you investigate in the 08-capstone-broken-app lab (lesson 21, the capstone).

It is the shop of the earlier labs, on Flask as in lesson 14, with all four signals turned on (see telemetry.py),
plus the changes listed under "What changed in 1.1.0" in this lab's README.md: the best coupon on every order, and a
payment timeout read from the setting PAYMENT_TIMEOUT_MS. Customers say checkout feels slow and sometimes fails.
Gather the evidence with the lab's tools before you change anything here.

Routes:
  GET       /          a short JSON description of the app
  GET       /health    {"status": "ok"}, for the health check; not traced, counted or logged
  GET       /products  the product list (fast)
  GET, POST /checkout  places a pretend order: an inventory lookup, the best coupon, then a payment
  GET       /report    the CPU-heavy sales report of the earlier labs (loadgen leaves it out in this lab)
Any other path returns 404 and is counted and logged under the route "other".

Settings (environment variables): PORT (default 8000), LOG_FILE (default: none; when set, each JSON log line is also
appended to that file, which Filebeat reads), PAYMENT_TIMEOUT_MS (default 2000), and the ones telemetry.py reads.
docker-compose.yml mounts this folder read-only, so after an edit to this file run: docker compose restart shop-demo
"""
import json
import logging
import os
import random
import signal
import threading
import time
from datetime import datetime, timezone

from flask import Flask, Response, g, request
from opentelemetry import trace

import telemetry

VERSION = "1.1.0"
SERVICE_NAME = "shop-demo"
PORT = int(os.environ.get("PORT", "8000"))
LOG_FILE = os.environ.get("LOG_FILE", "")
PAYMENT_TIMEOUT_MS = int(os.environ.get("PAYMENT_TIMEOUT_MS", "2000"))  # new in 1.1.0; 1.0.0 always waited 2 s
SLOW_PAYMENT_RATE = 0.01  # share of payments where the provider takes about 1 second
ROUTES = ("/", "/health", "/products", "/checkout", "/report")

PRODUCTS = [
    {"id": 1, "name": "Coffee mug", "price": 9.5},
    {"id": 2, "name": "Notebook", "price": 4.0},
    {"id": 3, "name": "Desk lamp", "price": 27.0},
    {"id": 4, "name": "Headphones", "price": 59.0},
    {"id": 5, "name": "Water bottle", "price": 12.5},
]

app = Flask(__name__)
tracer = trace.get_tracer(SERVICE_NAME)  # for the manual spans; uses the SDK once telemetry.setup() has run


# ---- logs: one JSON object per line, as in the earlier labs ----

_log_lock = threading.Lock()
_log_file = None  # opened in main() when LOG_FILE is set


def log(level, msg, **fields):
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
             "level": level, "service": SERVICE_NAME, "msg": msg}
    span_context = trace.get_current_span().get_span_context()
    if span_context.is_valid:  # inside a traced request: the same IDs as in Jaeger
        entry["trace_id"] = format(span_context.trace_id, "032x")
        entry["span_id"] = format(span_context.span_id, "016x")
    entry.update(fields)
    line = json.dumps(entry)
    with _log_lock:  # Flask serves requests on several threads: one whole line at a time
        print(line, flush=True)
        if _log_file is not None:
            _log_file.write(line + "\n")
            _log_file.flush()


# ---- coupons, new in 1.1.0 ----
# A code looks like SHOP-0123456-4821: a number, then a check value worked out from "SHOP-0123456", so that a
# mistyped code is refused (like the check digit of a card number). The shop has issued 500,000 codes, numbered
# from 0. They expire oldest first, and only the newest 20 are still valid.

COUPON_COUNT = 500_000
VALID_FROM = COUPON_COUNT - 20  # the first number that has not expired


def check_value(text):
    """A small hash of the characters of text, from 0 to 9972. Pure Python, so every call costs CPU time."""
    value = 0
    for ch in text:
        value = (value * 31 + ord(ch)) % 9973
    return value


def make_code(number):
    body = f"SHOP-{number:07d}"
    return f"{body}-{check_value(body):04d}"


def is_valid(code):
    """True when the code's check value is right and the coupon has not expired."""
    body, _, check = code.rpartition("-")
    return check_value(body) == int(check) and int(body[5:]) >= VALID_FROM


def discount_percent(code):
    return 5 + int(code[5:12]) % 16  # from 5 to 20 percent off


COUPONS = [make_code(n) for n in range(COUPON_COUNT)]          # every coupon ever issued
ACTIVE_COUPONS = [code for code in COUPONS if is_valid(code)]  # the valid ones, found once at start-up


def best_coupon():
    """The valid coupon with the biggest discount, as (code, percent), or (None, 0) when there is none."""
    best_code, best_percent = None, 0
    for code in COUPONS:
        if is_valid(code) and discount_percent(code) > best_percent:
            best_code, best_percent = code, discount_percent(code)
    return best_code, best_percent


# ---- the shop ----

class PaymentError(Exception):
    pass


def list_products():
    time.sleep(random.uniform(0.005, 0.03))  # pretend database query
    return {"products": PRODUCTS}


def lookup_inventory(items):
    time.sleep(random.uniform(0.02, 0.06))  # pretend call to the inventory service
    return items


def charge_payment(amount):
    """Pretend call to the payment provider. It answers in 50 to 200 ms, and now and then in about 1 second.
    The shop stops waiting after PAYMENT_TIMEOUT_MS and treats the payment as failed."""
    if random.random() < SLOW_PAYMENT_RATE:
        answer_ms = random.uniform(800, 1200)  # the provider is having a slow moment
    else:
        answer_ms = random.uniform(50, 200)
    if answer_ms > PAYMENT_TIMEOUT_MS:
        time.sleep(PAYMENT_TIMEOUT_MS / 1000)
        raise PaymentError(f"payment provider did not answer within {PAYMENT_TIMEOUT_MS} ms")
    time.sleep(answer_ms / 1000)
    return amount


def checkout():
    order_id = f"ord-{random.randint(10000, 99999)}"
    items = random.randint(1, 4)
    # Three manual spans, children of Flask's span for the request, as in lesson 14.
    with tracer.start_as_current_span("inventory.lookup") as span:
        span.set_attribute("shop.order.id", order_id)
        span.set_attribute("shop.order.item_count", items)
        lookup_inventory(items)
    with tracer.start_as_current_span("coupon.find_best") as span:  # new in 1.1.0
        code, percent = best_coupon()
        span.set_attribute("shop.coupon.percent", percent)
    price = sum(random.choice(PRODUCTS)["price"] for _ in range(items))
    amount = round(price * (100 - percent) / 100, 2)
    try:
        # If PaymentError escapes this block, the SDK records it on the span (an "exception" event, status Error).
        with tracer.start_as_current_span("payment.charge") as span:
            span.set_attribute("shop.order.id", order_id)
            span.set_attribute("shop.payment.timeout_ms", PAYMENT_TIMEOUT_MS)
            charge_payment(amount)
    except PaymentError as exc:
        fields = {"order_id": order_id, "items": items, "error": str(exc)}
        return 500, {"status": "failed", **fields}, {"msg": "checkout failed", **fields}
    fields = {"order_id": order_id, "items": items, "amount": amount, "coupon": code}
    return 200, {"status": "confirmed", **fields}, {"msg": "order confirmed", **fields}


def compute_report(days=30):
    """Deliberately slow, CPU-bound work, as in the earlier labs."""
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
def record_request(response):
    """Counts, times and logs every request except /health. Flask's span for the request is still the current
    span here, so the log line gets its trace_id."""
    if request.path == "/health":
        return response
    seconds = time.perf_counter() - g.get("start", time.perf_counter())
    route = request.path if request.path in ROUTES else "other"  # a fixed set of label values
    status = response.status_code
    telemetry.REQUESTS.labels(request.method, route, str(status)).inc()
    telemetry.DURATION.labels(request.method, route).observe(seconds)
    fields = dict(g.get("log_fields", {}))
    level = "error" if status >= 500 else "warning" if status >= 400 else "info"
    log(level, fields.pop("msg", "request"), method=request.method, route=route, path=request.path,
        status=status, duration_ms=round(seconds * 1000, 1), **fields)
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
    provider = telemetry.setup(app, SERVICE_NAME, VERSION)
    log("info", "shop-demo started", port=PORT, version=VERSION, payment_timeout_ms=PAYMENT_TIMEOUT_MS,
        active_coupons=len(ACTIVE_COUPONS))
    try:
        app.run(host="0.0.0.0", port=PORT, threaded=True)  # Flask's built-in server: fine for a lab, not production
    finally:
        provider.shutdown()  # exports the spans still waiting in the batch


if __name__ == "__main__":
    main()
