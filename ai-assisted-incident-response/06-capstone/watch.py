"""What the drill watches, read through the API server with kubectl get --raw (read-only).

  from watch import page_alerts, new_summary, sample, window, healthy    # as drill.py does

  page_alerts()       the active page alerts (severity=page) for namespace shop, in Alertmanager
  new_summary(start)  the first FIRING entry appended to ../04-alerts/summaries.log after byte start
  sample()            counters now, from the pods' own /metrics: loadgen's orders (all, failed)
                      and checkout's answers to POST /checkout (all, and those within 0.5 s)
  window(samples)     the change in those counters over the last WINDOW seconds
  healthy(w)          users are fine: fewer than 5% of orders failed, 95% answered within 0.5 s

The limits are the alert rules' own (../04-alerts/alert-rules.yaml). Reading the pods'
counters directly, instead of Prometheus's rates over 2 minutes, shows recovery within
seconds. Python standard library only.
"""
import json
import os
import re
import subprocess
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CTX = "kind-incident-lab"   # every command names the lab's context, never your current one
AM = "/api/v1/namespaces/monitoring/services/prometheus-alertmanager:9093/proxy/api/v2/alerts"
SUMMARIES = os.path.join(HERE, "..", "04-alerts", "summaries.log")
WINDOW = 30                 # seconds of healthy orders that count as recovered
MIN_ORDERS = 10             # orders the window must hold (loadgen sends about one a second)
HEADER = re.compile(r"^=== (\S+) \| FIRING \| (\S+) \|")
SERIES = re.compile(r"^(\w+)\{([^}]*)\} (\S+)$")   # name{labels} value, in the Prometheus text format


def now():
    return datetime.now(timezone.utc)


def parse(text):
    """'2026-12-13T14:04:47.512Z' -> a UTC datetime, or None."""
    try:
        return datetime.strptime(str(text)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def kube(path):
    """GET a path through the API server; None when it does not answer."""
    try:
        run = subprocess.run(["kubectl", "--context", CTX, "get", "--raw", path],
                             capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return None
    return run.stdout if run.returncode == 0 else None


def page_alerts():
    """[(alertname, startsAt)] of the active page alerts for namespace shop; None if no answer."""
    try:
        alerts = json.loads(kube(AM) or "")
    except ValueError:
        return None
    found = []
    for a in alerts if isinstance(alerts, list) else []:
        labels = a.get("labels", {})
        if (labels.get("severity") == "page" and labels.get("namespace") == "shop"
                and a.get("status", {}).get("state") == "active"):
            found.append((labels.get("alertname", "?"), parse(a.get("startsAt"))))
    return found


def new_summary(start):
    """(alertname, its summary lines) of the first FIRING entry after byte start, or None."""
    if not os.path.isfile(SUMMARIES):
        return None
    with open(SUMMARIES, encoding="utf-8", errors="replace") as f:
        f.seek(start)
        lines = f.read().splitlines()
    for i, line in enumerate(lines):
        head = HEADER.match(line)
        if head:
            body = []
            for more in lines[i + 1:]:
                if more.startswith(("---", "===")):
                    break
                body.append(more)
            return head.group(2), body
    return None


def ready_pods(app):
    try:
        items = json.loads(kube(f"/api/v1/namespaces/shop/pods?labelSelector=app%3D{app}") or "")["items"]
    except (ValueError, KeyError):
        return []
    return sorted(p["metadata"]["name"] for p in items
                  if not p["metadata"].get("deletionTimestamp")
                  and any(c.get("type") == "Ready" and c.get("status") == "True"
                          for c in p.get("status", {}).get("conditions", [])))


def series(pod):
    """{(metric, labels): value} from a pod's /metrics, through the API server's pod proxy."""
    text = kube(f"/api/v1/namespaces/shop/pods/{pod}:8080/proxy/metrics")
    if text is None:
        return None
    out = {}
    for line in text.splitlines():
        m = SERIES.match(line)
        if m:
            out[(m.group(1), m.group(2))] = float(m.group(3))
    return out


def sample():
    """The counters now, or None while loadgen or checkout has no ready pod to read."""
    loadgen, checkout = ready_pods("loadgen"), ready_pods("checkout")
    if not loadgen or not checkout:
        return None
    s = {"time": now(), "pods": (tuple(loadgen), tuple(checkout)), "orders": 0, "failed": 0, "answers": 0, "fast": 0}
    for pod in loadgen:
        m = series(pod)
        if m is None:
            return None
        for (name, labels), value in m.items():
            if name == "shop_loadgen_requests_total":
                s["orders"] += value
                code = labels.partition('"')[2].rstrip('"')   # code="503" -> 503
                if code == "error" or code.startswith("5"):   # as in CheckoutHighErrorRate
                    s["failed"] += value
    for pod in checkout:
        m = series(pod)
        if m is None:
            return None
        s["answers"] += m.get(("shop_http_request_duration_seconds_count", 'path="/checkout"'), 0)
        s["fast"] += m.get(("shop_http_request_duration_seconds_bucket", 'path="/checkout",le="0.5"'), 0)
    return s


def window(samples, since):
    """(start, orders, failed, answers, fast) over the last WINDOW seconds, or None if unknown.

    Only samples taken at or after since count, from the same pods as the newest one:
    a new pod starts its counters from 0.
    """
    last = samples[-1]
    same = [s for s in samples if s["time"] >= since and s["pods"] == last["pods"]]
    old = [s for s in same if (last["time"] - s["time"]).total_seconds() >= WINDOW]
    if not old:
        return None
    run = same[same.index(old[-1]):]
    keys = ("orders", "failed", "answers", "fast")
    if any(b[k] < a[k] for a, b in zip(run, run[1:]) for k in keys):
        return None  # a counter went down: a container restarted inside the window
    return (run[0]["time"],) + tuple(last[k] - run[0][k] for k in keys)


def healthy(w):
    _, orders, failed, answers, fast = w
    return orders >= MIN_ORDERS and answers > 0 and failed / orders < 0.05 and fast / answers >= 0.95
