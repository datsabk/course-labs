"""Webhook receiver for the 02-prometheus-alertmanager lab (lesson 8), also used by 03-grafana (lesson 11).

Alertmanager delivers every notification to a webhook receiver as an HTTP POST with a JSON body. This program
prints a one-line summary and the whole JSON body, so `docker compose logs webhook` shows the data that a chat
tool or a pager service would be sent. It uses only the Python standard library and listens on port 5001 inside
the obs-lab network (no port is published on your laptop). In 03-grafana, Grafana's contact point "webhook" posts
to it: Grafana's body has the same receiver, status and alerts fields, plus a few of its own.
"""

import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(os.environ.get("PORT", "5001"))


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size)
        try:
            payload = json.loads(body)
        except ValueError:
            print(f"Not JSON, ignored: {body[:200]!r}")
            self._reply(400, b"expected a JSON body\n")
            return
        when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        alerts = payload.get("alerts", [])
        print(f"=== {when} receiver={payload.get('receiver')} status={payload.get('status')} alerts={len(alerts)} ===")
        print(json.dumps(payload, indent=2))  # keeps Alertmanager's field order
        self._reply(200, b"ok\n")

    def do_GET(self):
        # A quick check from another container on obs-lab:  wget -qO- http://webhook:5001/
        self._reply(200, b"webhook receiver is running\n")

    def _reply(self, status, text):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, format, *args):
        pass  # the summary line above replaces the default access log line


if __name__ == "__main__":
    print(f"Webhook receiver listening on port {PORT}")
    HTTPServer(("", PORT), Handler).serve_forever()
