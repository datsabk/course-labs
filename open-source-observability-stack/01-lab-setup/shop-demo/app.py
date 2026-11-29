"""shop-demo: a tiny web shop API for the Open-Source Observability Stack labs.

It uses the Python standard library only, so it runs on the plain python image with no install step.

Routes:
  GET       /          a short JSON description of the app
  GET       /health    {"status": "ok"}, for health checks
  GET       /products  the product list (fast)
  GET, POST /checkout  places a pretend order: an inventory lookup, then a payment. Usually 0.1 to 0.3 s;
                       SLOW_CHECKOUT_RATE of them take about 1 s and CHECKOUT_ERROR_RATE of them fail with 500
  GET       /report    a CPU-heavy sales report (pure computation, roughly 0.1 s depending on your CPU)
  GET       /metrics   Prometheus text format: request counts and durations, in-flight requests, orders
Any other path returns 404 and is counted under the route label "other", so that random URLs cannot create
an unlimited number of metric series.

Logs: one JSON line per request on stdout and, when LOG_FILE is set, appended to that file too.
Requests to /health and /metrics are counted in the metrics but not logged, to keep the logs readable.

Settings (environment variables): PORT (default 8000), LOG_FILE (default: none),
SLOW_CHECKOUT_RATE (default 0.05), CHECKOUT_ERROR_RATE (default 0.03).
"""
import json
import os
import random
import signal
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0.0"
PORT = int(os.environ.get("PORT", "8000"))
LOG_FILE = os.environ.get("LOG_FILE", "")
SLOW_CHECKOUT_RATE = float(os.environ.get("SLOW_CHECKOUT_RATE", "0.05"))
CHECKOUT_ERROR_RATE = float(os.environ.get("CHECKOUT_ERROR_RATE", "0.03"))

ROUTES = ("/", "/health", "/products", "/checkout", "/report", "/metrics")
QUIET_ROUTES = ("/health", "/metrics")  # counted, not logged
# Upper bounds (le) of the latency histogram buckets, in seconds. +Inf is added when the metrics are written.
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)

PRODUCTS = [
    {"id": 1, "name": "Coffee mug", "price": 9.5},
    {"id": 2, "name": "Notebook", "price": 4.0},
    {"id": 3, "name": "Desk lamp", "price": 27.0},
    {"id": 4, "name": "Headphones", "price": 59.0},
    {"id": 5, "name": "Water bottle", "price": 12.5},
]

# ---- metrics: plain dictionaries behind one lock ----

_lock = threading.Lock()
_requests = {}   # (method, route, status) -> number of requests
_durations = {}  # (method, route) -> {"buckets": [count per bucket], "sum": seconds, "count": n}
_orders = {"confirmed": 0, "failed": 0}
_in_flight = 0
START_TIME = time.time()


def record_request(method, route, status, seconds):
    with _lock:
        key = (method, route, str(status))
        _requests[key] = _requests.get(key, 0) + 1
        d = _durations.setdefault((method, route), {"buckets": [0] * len(BUCKETS), "sum": 0.0, "count": 0})
        for i, bound in enumerate(BUCKETS):
            if seconds <= bound:
                d["buckets"][i] += 1
                break  # slower than every bound: only the +Inf bucket (the count) includes it
        d["sum"] += seconds
        d["count"] += 1


def record_order(result):
    with _lock:
        _orders[result] += 1


def change_in_flight(delta):
    global _in_flight
    with _lock:
        _in_flight += delta


def _labels(**labels):
    return "{" + ",".join(f'{k}="{v}"' for k, v in labels.items()) + "}"


def render_metrics():
    """The metrics in the Prometheus text exposition format (version 0.0.4)."""
    with _lock:
        requests = dict(_requests)
        durations = {k: {"buckets": list(v["buckets"]), "sum": v["sum"], "count": v["count"]}
                     for k, v in _durations.items()}
        orders = dict(_orders)
        in_flight = _in_flight
    out = ["# HELP http_requests_total Total HTTP requests handled, by method, route and status code.",
           "# TYPE http_requests_total counter"]
    for (method, route, status), n in sorted(requests.items()):
        out.append(f"http_requests_total{_labels(method=method, route=route, status=status)} {n}")
    out += ["# HELP http_request_duration_seconds Time spent handling HTTP requests, in seconds.",
            "# TYPE http_request_duration_seconds histogram"]
    for (method, route), d in sorted(durations.items()):
        cumulative = 0
        for bound, n in zip(BUCKETS, d["buckets"]):
            cumulative += n  # buckets are cumulative: le="0.1" counts every request that took 0.1 s or less
            out.append(f"http_request_duration_seconds_bucket{_labels(method=method, route=route, le=repr(bound))} {cumulative}")
        out.append(f"http_request_duration_seconds_bucket{_labels(method=method, route=route, le='+Inf')} {d['count']}")
        out.append(f"http_request_duration_seconds_sum{_labels(method=method, route=route)} {d['sum']!r}")
        out.append(f"http_request_duration_seconds_count{_labels(method=method, route=route)} {d['count']}")
    out += ["# HELP http_requests_in_flight HTTP requests being handled right now.",
            "# TYPE http_requests_in_flight gauge",
            f"http_requests_in_flight {in_flight}",
            "# HELP shop_orders_total Checkout attempts, by result.",
            "# TYPE shop_orders_total counter"]
    out += [f"shop_orders_total{_labels(result=r)} {n}" for r, n in sorted(orders.items())]
    out += ["# HELP shop_demo_info Information about the running app. The value is always 1.",
            "# TYPE shop_demo_info gauge",
            f"shop_demo_info{_labels(version=VERSION)} 1",
            "# HELP process_start_time_seconds Start time of the process since the Unix epoch, in seconds.",
            "# TYPE process_start_time_seconds gauge",
            f"process_start_time_seconds {START_TIME!r}"]
    return "\n".join(out) + "\n"


# ---- logs: one JSON object per line ----

_log_lock = threading.Lock()
_log_file = None


def log(level, msg, **fields):
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
             "level": level, "service": "shop-demo", "msg": msg}
    entry.update(fields)
    line = json.dumps(entry)
    with _log_lock:
        print(line, flush=True)
        if _log_file is not None:
            _log_file.write(line + "\n")
            _log_file.flush()


# ---- the shop ----

class PaymentError(Exception):
    pass


def list_products():
    time.sleep(random.uniform(0.005, 0.03))  # pretend database query
    return {"products": PRODUCTS}


def lookup_inventory(items):
    time.sleep(random.uniform(0.02, 0.06))  # pretend call to an inventory service
    return items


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
    lookup_inventory(items)
    amount = round(sum(random.choice(PRODUCTS)["price"] for _ in range(items)), 2)
    try:
        charge_payment(amount)
    except PaymentError as exc:
        record_order("failed")
        fields = {"order_id": order_id, "items": items, "error": str(exc)}
        return 500, {"status": "failed", **fields}, {"msg": "checkout failed", **fields}
    record_order("confirmed")
    fields = {"order_id": order_id, "items": items, "amount": amount}
    return 200, {"status": "confirmed", **fields}, {"msg": "order confirmed", **fields}


def compute_report(days=30):
    """Deliberately slow, CPU-bound work, so that a profiler has something wide to show (07-pyroscope)."""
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


class Handler(BaseHTTPRequestHandler):
    server_version = "shop-demo/" + VERSION

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def log_message(self, format, *args):
        pass  # the default access log is replaced by the JSON lines written in _handle

    def _handle(self, method):
        path = self.path.split("?", 1)[0]
        route = path if path in ROUTES else "other"
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)  # read and ignore any request body
        change_in_flight(1)
        start = time.perf_counter()
        try:
            status, body, ctype, fields = self._dispatch(method, route)
        except Exception as exc:  # a bug in one request must not stop the server
            status, body, ctype = 500, json.dumps({"error": "internal error"}).encode(), "application/json"
            fields = {"msg": "unhandled error", "error": repr(exc)}
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the client went away before the answer was sent
        seconds = time.perf_counter() - start
        change_in_flight(-1)
        record_request(method, route, status, seconds)
        if route not in QUIET_ROUTES:
            level = "error" if status >= 500 else "warning" if status >= 400 else "info"
            msg = fields.pop("msg", "request")
            log(level, msg, method=method, route=route, path=path, status=status,
                duration_ms=round(seconds * 1000, 1), **fields)

    def _dispatch(self, method, route):
        """(status, body bytes, content type, extra log fields) for one request."""
        if route == "/metrics" and method == "GET":
            return 200, render_metrics().encode(), "text/plain; version=0.0.4; charset=utf-8", {}
        if method == "POST" and route != "/checkout":
            status, payload, fields = 405, {"error": "method not allowed"}, {}
        elif route == "/":
            status, payload, fields = 200, {"service": "shop-demo", "version": VERSION, "routes": list(ROUTES)}, {}
        elif route == "/health":
            status, payload, fields = 200, {"status": "ok"}, {}
        elif route == "/products":
            status, payload, fields = 200, list_products(), {}
        elif route == "/checkout":
            status, payload, fields = checkout()
        elif route == "/report":
            status, payload, fields = 200, build_report(), {}
        else:
            status, payload, fields = 404, {"error": "not found"}, {}
        return status, json.dumps(payload).encode(), "application/json", fields


def _stop(signum, frame):
    raise SystemExit(0)  # docker compose stop sends SIGTERM; exit at once instead of waiting to be killed


def main():
    global _log_file
    signal.signal(signal.SIGTERM, _stop)
    if LOG_FILE:
        os.makedirs(os.path.dirname(LOG_FILE) or ".", exist_ok=True)
        _log_file = open(LOG_FILE, "a", encoding="utf-8")
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    log("info", "shop-demo started", port=PORT, version=VERSION)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
