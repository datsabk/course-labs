"""loadgen: sends a steady stream of pretend shoppers to shop-demo, so that every graph in the labs has data.

It uses the Python standard library only. Settings (environment variables):
  TARGET      base URL of the app (default http://shop-demo:8000)
  RATE        requests per second (default 5)
  SKIP_PATHS  paths to leave out of the mix, comma-separated (default: none). 07-pyroscope sets "/report",
              so that every CPU-heavy report in its profiles is one you sent yourself.

Every 30 seconds it prints one summary line, for example:
  loadgen: last 30s: 143 ok, 4 error responses, 0 without a response
"""
import os
import random
import signal
import sys
import time
import urllib.error
import urllib.request

TARGET = os.environ.get("TARGET", "http://shop-demo:8000").rstrip("/")
RATE = float(os.environ.get("RATE", "5"))
SKIP_PATHS = {p.strip() for p in os.environ.get("SKIP_PATHS", "").split(",") if p.strip()}
SUMMARY_EVERY = 30  # seconds
# (weight, method, path): most visitors browse, some buy, a few open the report
MIX = [(60, "GET", "/products"), (25, "POST", "/checkout"), (10, "GET", "/"), (5, "GET", "/report")]
MIX = [entry for entry in MIX if entry[2] not in SKIP_PATHS]


def send(method, path):
    """The HTTP status code of one request, or None when the app did not answer at all."""
    data = b"" if method == "POST" else None
    req = urllib.request.Request(TARGET + path, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
            return resp.status
    except urllib.error.HTTPError as exc:  # the app answered with 4xx or 5xx
        exc.read()
        return exc.code
    except OSError:  # connection refused, timed out, name not found (URLError is an OSError)
        return None


def main():
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))
    if not MIX:
        sys.exit("loadgen: SKIP_PATHS leaves no requests to send")
    print(f"loadgen: sending about {RATE:g} requests per second to {TARGET}", flush=True)
    if SKIP_PATHS:
        print(f"loadgen: leaving out {', '.join(sorted(SKIP_PATHS))}", flush=True)
    weights = [w for w, _, _ in MIX]
    counts = {"ok": 0, "error": 0, "none": 0}
    last_summary = time.monotonic()
    while True:
        started = time.monotonic()
        _, method, path = random.choices(MIX, weights=weights)[0]
        status = send(method, path)
        if status is None:
            counts["none"] += 1
        elif status >= 400:
            counts["error"] += 1
        else:
            counts["ok"] += 1
        now = time.monotonic()
        if now - last_summary >= SUMMARY_EVERY:
            print(f"loadgen: last {SUMMARY_EVERY}s: {counts['ok']} ok, {counts['error']} error responses, "
                  f"{counts['none']} without a response", flush=True)
            counts = dict.fromkeys(counts, 0)
            last_summary = now
        time.sleep(max(0.0, 1.0 / RATE - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
