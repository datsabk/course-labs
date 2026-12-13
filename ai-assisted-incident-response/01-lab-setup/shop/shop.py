"""The lab's small shop app: one file, four roles, chosen by the ROLE variable.

  checkout  takes an order: reads the cart, then asks payment to charge it
  cart      returns the cart, and keeps a price cache in memory (CACHE_MB)
  payment   approves a charge, or declines about 1 in 20 (a stand-in: no money moves).
            Two fault settings, both 0 (off) unless 04-alerts/break.sh sets them:
            FAIL_PERCENT fails that share of charges with 500, DELAY_MS slows each one.
  loadgen   sends one checkout request per second, like a steady trickle of shoppers

Every role answers on port 8080: GET / names the service, GET /healthz is the
readiness probe and GET /metrics serves Prometheus metrics. Logs go to standard
output as "LEVEL message"; kubectl logs --timestamps adds the time.

The emails, card number, token and key in the logs are fake values, planted so
that you can watch a redactor remove them. Python standard library only.
"""
import json
import os
import random
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.8.0"
ROLE = os.environ.get("ROLE", "")
PORT = 8080
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)  # seconds
USERS = ("ana@example.com", "ben@example.com", "chen@example.com")  # fake
TEST_CARD = "4242 4242 4242 4242"  # a published test card number, not a real one

lock = threading.Lock()
handled = {}  # (path, status code) -> requests handled
timings = {}  # path -> one count per bucket, then the sum and the count
sent = {}     # loadgen only: result -> checkout requests sent
orders = [1000]
config = {}


def log(level, message):
    print(f"{level} {message}", flush=True)


def need_url(name):
    """Read a required URL setting, or stop at start-up the way a real app does."""
    value = os.environ.get(name, "")
    if not value:
        log("ERROR", f"{name} is not set")
        sys.exit(1)
    if not value.startswith(("http://", "https://")):
        log("ERROR", f"{name} is not a URL: {value}")
        sys.exit(1)
    return value.rstrip("/")


def call(method, url, payload=None):
    """Send JSON, return (status code, JSON reply). Raises OSError if nobody answers."""
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as err:  # the service answered, with an error code
        return err.code, {}


def observe(path, code, seconds):
    with lock:
        handled[(path, code)] = handled.get((path, code), 0) + 1
        t = timings.setdefault(path, [0] * len(BUCKETS) + [0.0, 0])
        for i, le in enumerate(BUCKETS):
            if seconds <= le:
                t[i] += 1
        t[-2] += seconds
        t[-1] += 1


def metrics_text():
    """Prometheus text format, written by hand to keep the app dependency-free."""
    name = "shop_http_request_duration_seconds"
    out = ["# HELP shop_http_requests_total Requests handled, by path and status code.",
           "# TYPE shop_http_requests_total counter"]
    with lock:
        for (path, code), n in sorted(handled.items()):
            out.append(f'shop_http_requests_total{{path="{path}",code="{code}"}} {n}')
        out += [f"# HELP {name} Time taken to handle a request.", f"# TYPE {name} histogram"]
        for path, t in sorted(timings.items()):
            for le, n in zip(BUCKETS, t):
                out.append(f'{name}_bucket{{path="{path}",le="{le}"}} {n}')
            out.append(f'{name}_bucket{{path="{path}",le="+Inf"}} {t[-1]}')
            out.append(f'{name}_sum{{path="{path}"}} {t[-2]:.6f}')
            out.append(f'{name}_count{{path="{path}"}} {t[-1]}')
        if ROLE == "loadgen":
            out += ["# HELP shop_loadgen_requests_total Checkout requests sent, by result.",
                    "# TYPE shop_loadgen_requests_total counter"]
            for result, n in sorted(sent.items()):
                out.append(f'shop_loadgen_requests_total{{code="{result}"}} {n}')
    return "\n".join(out) + "\n"


def home(_body):
    return 200, {"service": ROLE, "version": VERSION}


def get_cart(_body):
    items = random.randint(1, 5)
    total = round(items * 7.5, 2)
    log("INFO", f"GET /cart 200 items={items} total={total:.2f}")
    return 200, {"items": items, "total": total}


def pay(body):
    charge = json.loads(body or b"{}")
    if config.get("delay"):  # DELAY_MS, set by 04-alerts/break.sh slow
        time.sleep(config["delay"])
    if random.random() * 100 < config.get("fail_percent", 0):  # 04-alerts/break.sh errors
        log("ERROR", f"POST /pay 500 order={charge.get('order')} charge failed: processor error")
        return 500, {"error": "processor error"}
    if random.random() < 0.05:
        log("WARN", f"payment declined user={charge.get('user')} card={charge.get('card')} "
                    f"amount={charge.get('amount')}")
        return 402, {"status": "declined"}
    log("INFO", f"payment approved order={charge.get('order')} amount={charge.get('amount')}")
    return 200, {"status": "approved"}


def checkout(_body):
    with lock:
        orders[0] += 1
        order = orders[0]
    try:
        code, cart = call("GET", config["cart"] + "/cart")
    except OSError as err:
        log("ERROR", f"POST /checkout 503 order={order} cart unavailable: {err}")
        return 503, {"error": "cart unavailable"}
    if code != 200:
        log("ERROR", f"POST /checkout 502 order={order} cart answered {code}")
        return 502, {"error": f"cart answered {code}"}
    charge = {"order": order, "user": random.choice(USERS), "card": TEST_CARD,
              "amount": cart["total"]}
    try:
        code, _ = call("POST", config["payment"] + "/pay", charge)
    except OSError as err:
        log("ERROR", f"POST /checkout 503 order={order} payment unavailable: {err}")
        return 503, {"error": "payment unavailable"}
    if code == 402:
        log("WARN", f"POST /checkout 402 order={order} payment declined")
        return 402, {"order": order, "status": "declined"}
    if code != 200:
        log("ERROR", f"POST /checkout 502 order={order} payment answered {code}")
        return 502, {"error": f"payment answered {code}"}
    log("INFO", f"POST /checkout 200 order={order} total={cart['total']:.2f}")
    return 200, {"order": order, "status": "paid"}


ROUTES = {"checkout": {("POST", "/checkout"): checkout},
          "cart": {("GET", "/cart"): get_cart},
          "payment": {("POST", "/pay"): pay}}.get(ROLE, {})
ROUTES[("GET", "/")] = home


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # the app writes its own log lines

    def reply(self, code, text, content_type="application/json"):
        data = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            self.reply(200, "ok\n", "text/plain")
        elif self.path == "/metrics":  # Prometheus 3 needs a valid Content-Type here
            self.reply(200, metrics_text(), "text/plain; version=0.0.4; charset=utf-8")
        else:
            self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        start = time.monotonic()
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        handler = ROUTES.get((method, self.path))
        code, reply = handler(body) if handler else (404, {"error": "not found"})
        self.reply(code, json.dumps(reply) + "\n")
        observe(self.path if handler else "other", code, time.monotonic() - start)


def loadgen():
    url = config["checkout"] + "/checkout"
    window, started = {}, time.monotonic()
    while True:
        try:
            result = str(call("POST", url, {})[0])
        except OSError as err:
            result = "error"
            log("WARN", f"checkout did not answer: {err}")
        with lock:
            sent[result] = sent.get(result, 0) + 1
        window[result] = window.get(result, 0) + 1
        if time.monotonic() - started >= 60:
            counts = " ".join(f"{k}={v}" for k, v in sorted(window.items()))
            log("INFO", f"sent in the last minute: {counts}")
            window, started = {}, time.monotonic()
        time.sleep(1)


def stop(_signum, _frame):
    log("INFO", f"{ROLE} stopping")
    sys.exit(0)


def main():
    # As PID 1 in its container, Python would ignore SIGTERM without a handler,
    # and every pod deletion would wait out the 30-second grace period.
    signal.signal(signal.SIGTERM, stop)
    log("INFO", f"starting {ROLE} {VERSION}")
    if ROLE == "checkout":
        config["cart"] = need_url("CART_URL")
        config["payment"] = need_url("PAYMENT_URL")
        log("DEBUG", f"payment client ready url={config['payment']} api_key=PLANTED-7f3a9c")
        log("DEBUG", "outgoing headers Authorization: Bearer eyJ0eXAiOiJKV1Qi.fake.sig")
    elif ROLE == "cart":
        size = int(os.environ.get("CACHE_MB", "40"))
        log("INFO", f"loading price cache: {size} MiB")
        config["cache"] = bytearray(b"\x01") * (size * 1024 * 1024)  # really uses the memory
        log("INFO", "price cache loaded")
    elif ROLE == "loadgen":
        config["checkout"] = need_url("CHECKOUT_URL")
    elif ROLE == "payment":
        # Fault settings for the alert lab, both off by default.
        config["fail_percent"] = int(os.environ.get("FAIL_PERCENT", "0"))
        config["delay"] = int(os.environ.get("DELAY_MS", "0")) / 1000
    else:
        log("ERROR", f"ROLE must be checkout, cart, payment or loadgen, not {ROLE!r}")
        sys.exit(1)
    server = ThreadingHTTPServer(("", PORT), Handler)
    log("INFO", f"{ROLE} listening on port {PORT}")
    if ROLE == "loadgen":
        threading.Thread(target=server.serve_forever, daemon=True).start()
        loadgen()
    else:
        server.serve_forever()


if __name__ == "__main__":
    main()
