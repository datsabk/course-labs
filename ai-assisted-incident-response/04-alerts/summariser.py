"""The alert summariser: a webhook receiver for Alertmanager that writes AI summaries.

Alertmanager POSTs every notification for shop-oncall to /alert (webhook.yaml). The
summariser answers at once, then, one alert at a time:
  1. enriches it: the namespace's pods, recent events and four metrics (enrich.py)
  2. redacts alert and context with ../03-triage/redact.py (the rules of lesson 7)
  3. asks the local model for three lines (prompts/summary.md): impact, likely cause, first check
  4. appends them to summaries.log, with the raw alert attached
It never changes the cluster: its token can only read. Python standard library only.

  docker compose up -d summariser     # start it (compose.yaml)
  docker compose logs summariser      # its start-up checks, then one line per alert
"""
import json
import os
import queue
import re
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from enrich import OUT, PROM, context, kube_get, pods

sys.path.append("/triage")  # ../03-triage, mounted read-only by compose.yaml
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "03-triage"))  # outside Docker
from redact import redact  # noqa: E402

PORT = 9095
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "summaries.log")
PROMPT = os.path.join(HERE, "prompts", "summary.md")
MODEL = os.environ.get("MODEL", "llama3.2:3b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
NAME = re.compile(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?")  # a Kubernetes namespace name
FORMAT = ("Impact:", "Likely cause:", "First check:")
READ_ONLY = ("get", "describe", "logs", "events")
OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 250}
jobs = queue.Queue()


def alert_text(alert):
    labels = alert.get("labels", {})
    lines = [f"alertname: {labels.get('alertname', '?')}, firing since {alert.get('startsAt', '?')[:19]}Z",
             "labels: " + " ".join(f"{k}={v}" for k, v in sorted(labels.items()) if k != "alertname")]
    for key in ("summary", "description"):
        if key in alert.get("annotations", {}):
            lines.append(f"{key}: {alert['annotations'][key]}")
    return "\n".join(lines)


def fill(template, alert, ctx):
    for slot, text in (("=== ALERT ===\n", alert), ("=== CONTEXT ===\n", ctx)):
        if slot not in template:
            raise ValueError(f"{PROMPT} has no {slot.strip()!r} line")
        template = template.replace(slot, slot + text.rstrip("\n") + "\n", 1)
    return template


def ask(prompt):
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                       "stream": False, "options": OPTIONS}).encode()
    request = urllib.request.Request(OLLAMA + "/api/chat", data=body,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode()).get("message", {}).get("content", "").strip()


def check(answer):
    """Keep the three lines, and warn when the answer breaks the prompt's rules."""
    found = {}
    for line in answer.splitlines():
        line = line.replace("**", "").strip()  # small models like **bold** labels
        for prefix in FORMAT:
            if line.lower().startswith(prefix.lower()) and prefix not in found:
                found[prefix] = f"{prefix} {line[len(prefix):].strip()}"
    if len(found) < 3:
        return answer.splitlines(), ["WARNING: not the three lines asked for: read it with care"]
    words = found["First check:"][len("First check:"):].strip().strip("`").split()
    verb, skip = None, False
    for word in words[1:]:  # the first word after kubectl that is not a flag or its value
        if skip or word.startswith("-"):
            skip = word in ("-n", "--namespace", "--context")
            continue
        verb = word
        break
    warnings = []
    if not words or words[0] != "kubectl" or verb not in READ_ONLY:
        warnings.append("WARNING: First check is not a read-only kubectl command: do not run it as it is")
    return [found[p] for p in FORMAT], warnings


def record(alert, lines, note):
    labels = alert.get("labels", {})
    head = (f"=== {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} | {alert.get('status', '?').upper()} | "
            f"{labels.get('alertname', '?')} | "
            + " ".join(f"{k}={v}" for k, v in sorted(labels.items()) if k != "alertname"))
    entry = [head] + lines + [f"--- {note}", "--- raw alert, as Alertmanager sent it:",
                              json.dumps(alert, indent=2, sort_keys=True)]
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("\n".join(entry) + "\n\n")


def summarise(alert):
    labels = alert.get("labels", {})
    name = labels.get("alertname", "?")
    if alert.get("status") != "firing":  # resolved: one line for the record, no model call
        record(alert, [f"Resolved: {name} stopped firing at {alert.get('endsAt', '?')[:19]}Z"],
               "no model call for a resolved alert")
        print(f"resolved recorded: {name}", flush=True)
        return
    ns = labels.get("namespace", "shop")
    ns = ns if NAME.fullmatch(ns) else "shop"
    start = time.time()
    ctx, found = redact(context(ns))
    text, more = redact(alert_text(alert))
    with open(PROMPT, encoding="utf-8") as f:
        prompt = fill(f.read(), text, ctx)
    if os.path.isdir(OUT):  # exactly what the model read, to check the summary against
        with open(os.path.join(OUT, "last-prompt.txt"), "w", encoding="utf-8") as f:
            f.write(prompt)
    try:
        answer = ask(prompt)
        lines, warnings = check(answer) if answer else ([], ["WARNING: the model's answer was empty"])
    except (OSError, ValueError) as err:  # Ollama down, too slow or garbled
        lines, warnings = [], [f"WARNING: no answer from the model ({err}): read the raw alert"]
    seconds = time.time() - start
    record(alert, lines + warnings, f"model {MODEL}, {seconds:.0f} s, "
                                    f"{sum((found + more).values())} values redacted, prompt in out/last-prompt.txt")
    print(f"summary written: {name} ({seconds:.0f} s)", flush=True)


def worker():
    while True:
        alert = jobs.get()
        try:
            summarise(alert)
        except Exception as err:  # one bad alert must not stop the next, and the raw alert still goes out
            record(alert, [f"WARNING: no summary ({err}): read the raw alert"], "summariser error")
            print(f"FAILED to summarise {alert.get('labels', {}).get('alertname', '?')}: {err}", flush=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # one line per notification is printed below instead

    def reply(self, code, payload):
        data = (json.dumps(payload) + "\n").encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # GET /healthz: is the receiver up?
        if self.path == "/healthz":
            self.reply(200, {"status": "ok"})
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/alert":
            return self.reply(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            alerts = [a for a in body["alerts"] if isinstance(a, dict)]
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"error": "expected the JSON body of an Alertmanager webhook"})
        for alert in alerts:
            jobs.put(alert)  # the slow part runs in worker(), after the reply
        print(f"received a {body.get('status')} notification for {body.get('receiver')}: "
              f"{len(alerts)} alert(s) queued", flush=True)
        self.reply(200, {"status": "queued", "alerts": len(alerts)})


def ollama_ready():
    with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=10) as response:
        names = [m.get("name") for m in json.loads(response.read().decode()).get("models", [])]
    if MODEL not in names:
        raise RuntimeError(f"{MODEL} is not pulled: run ollama pull {MODEL}")
    return f"{MODEL} is pulled, at {OLLAMA}"


CHECKS = [  # (name, check, what to do when it fails)
    ("kubernetes", lambda: f"read-only access to namespace shop ({len(pods('shop'))} pods)",
     "run ./connect.sh"),
    ("prometheus", lambda: f"the query up returned {len(kube_get(PROM + '?query=up')['data']['result'])} series",
     "run ./connect.sh"),
    ("ollama", ollama_ready, "start Ollama; on Linux read README.md"),
]

if __name__ == "__main__":
    server = ThreadingHTTPServer(("", PORT), Handler)
    print(f"summariser: listening on port {PORT}, model {MODEL}", flush=True)
    for name, test, hint in CHECKS:
        try:
            print(f"check {name}: ok, {test()}", flush=True)
        except Exception as err:
            print(f"check {name}: FAILED ({err}): {hint}", flush=True)
    threading.Thread(target=worker, daemon=True).start()
    server.serve_forever()
