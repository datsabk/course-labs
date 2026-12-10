"""A tiny HTTP service around app/budget.py (Python standard library only). Run it from the lab folder:

    python3 -m app.server
    curl 'http://127.0.0.1:8088/budget?slo=99.9&downtime=21.6'

It listens on 127.0.0.1 port 8088 only, so nothing else on your network can reach it. Stop it with Ctrl+C.
The unit tests and the CI workflow do not start it: they test app/budget.py directly.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from app.budget import allowed_downtime_minutes, budget_left_percent

ADDRESS = ("127.0.0.1", 8088)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/healthz":
            return self.reply(200, {"status": "ok"})
        if url.path != "/budget":
            return self.reply(404, {"error": "try /budget?slo=99.9&downtime=21.6"})
        query = parse_qs(url.query)
        try:
            slo = float(query.get("slo", ["99.9"])[0])
            days = int(query.get("days", ["30"])[0])
            downtime = float(query.get("downtime", ["0"])[0])
            body = {"slo": slo, "days": days,
                    "allowed_minutes": round(allowed_downtime_minutes(slo, days), 1),
                    "left_percent": budget_left_percent(slo, downtime, days)}
        except ValueError as error:
            return self.reply(400, {"error": str(error)})
        return self.reply(200, body)

    def reply(self, code, body):
        data = (json.dumps(body) + "\n").encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print(f"budget service on http://{ADDRESS[0]}:{ADDRESS[1]} (Ctrl+C to stop)")
    try:
        HTTPServer(ADDRESS, Handler).serve_forever()
    except KeyboardInterrupt:
        pass
