"""Enrichment for the alert summariser: what the cluster looks like right now.

  from enrich import context    # context("shop") -> the PODS, EVENTS and METRICS blocks

Every call goes to the API server as the ServiceAccount alert-summariser, with the
read-only token and CA certificate that connect.sh wrote to out/. Prometheus is
queried through the API server's service proxy, like the other scripts in this
folder. A source that cannot be read becomes "(not collected: ...)", so a summary
still goes out without it. Python standard library only.
"""
import json
import os
import ssl
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
KUBE = os.environ.get("KUBE_API", "https://incident-lab-control-plane:6443")
PROM = "/api/v1/namespaces/monitoring/services/prometheus-server:80/proxy/api/v1/query"
EVENT_MINUTES = 30
EVENT_LINES = 12
METRICS = [  # (what it shows, PromQL with %s for the namespace); rates over 2 minutes
    ("orders by result, per second (loadgen)",
     'sum by (code) (rate(shop_loadgen_requests_total{namespace="%s"}[2m]))'),
    ("answers by app, path and code, per second",
     'sum by (app, path, code) (rate(shop_http_requests_total{namespace="%s"}[2m]))'),
    ("p95 answer time by app, in seconds",
     'histogram_quantile(0.95, sum by (app, le) '
     '(rate(shop_http_request_duration_seconds_bucket{namespace="%s"}[2m])))'),
    ("container restarts in the last 10 minutes",
     'increase(kube_pod_container_status_restarts_total{namespace="%s"}[10m]) > 0'),
]


def kube_get(path):
    """GET from the API server; the token is read anew each time, so connect.sh can renew it."""
    with open(os.path.join(OUT, "token"), encoding="utf-8") as f:
        token = f.read().strip()
    tls = ssl.create_default_context(cafile=os.path.join(OUT, "ca.crt"))
    request = urllib.request.Request(KUBE + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=10, context=tls) as response:
        return json.loads(response.read().decode())


def pods(ns):
    lines = []
    for pod in kube_get(f"/api/v1/namespaces/{ns}/pods")["items"]:
        cs = pod["status"].get("containerStatuses", [])
        waiting = [c["state"]["waiting"].get("reason", "") for c in cs if "waiting" in c.get("state", {})]
        ended = [c["lastState"]["terminated"].get("reason", "") for c in cs
                 if "terminated" in c.get("lastState", {})]
        lines.append(f"{pod['metadata']['name']}: {waiting[0] if waiting else pod['status'].get('phase', '?')}, "
                     f"ready {sum(1 for c in cs if c.get('ready'))}/{len(cs)}, "
                     f"restarts {sum(c.get('restartCount', 0) for c in cs)}"
                     + (f", last run ended: {ended[0]}" if ended else ""))
    return lines


def when(event):
    return (event.get("lastTimestamp") or event.get("eventTime")
            or event["metadata"].get("creationTimestamp") or "")[:19]


def events(ns):
    since = (datetime.now(timezone.utc) - timedelta(minutes=EVENT_MINUTES)).strftime("%Y-%m-%dT%H:%M:%S")
    lines = []
    for e in sorted(kube_get(f"/api/v1/namespaces/{ns}/events")["items"], key=when):
        if when(e) < since:
            continue
        obj = e.get("involvedObject", {})
        count = f" (x{e['count']})" if (e.get("count") or 1) > 1 else ""
        lines.append(f"{when(e)[11:]}Z {e.get('type', '?')} {e.get('reason', '?')} "
                     f"{obj.get('kind', '?').lower()}/{obj.get('name', '?')}: "
                     f"{(e.get('message') or '').strip()}{count}")
    return lines[-EVENT_LINES:]


def metrics(ns):
    lines = []
    for title, query in METRICS:
        answer = kube_get(PROM + "?" + urllib.parse.urlencode({"query": query % ns}))
        parts = []
        for series in answer["data"]["result"]:
            value = float(series["value"][1])
            if value != value:  # NaN: no requests in the window
                continue
            m = series["metric"]
            name = " ".join(m[k] for k in ("app", "path", "code", "pod") if k in m) or "all"
            parts.append(f"{name}={value:.3g}")
        lines.append(f"{title}: {', '.join(sorted(parts)) or 'none'}")
    return lines


def section(title, read, ns):
    try:
        lines = read(ns)
    except Exception as err:  # enrichment helps, but a summary still goes out without it
        lines = [f"(not collected: {err})"]
    return [f"=== {title} ==="] + (lines or ["(none)"]) + [""]


def context(ns):
    out = section(f"PODS | namespace {ns}", pods, ns)
    out += section(f"EVENTS | namespace {ns}, last {EVENT_MINUTES} minutes, newest last, UTC", events, ns)
    out += section("METRICS | Prometheus, over the last 2 minutes", metrics, ns)
    return "\n".join(out)
