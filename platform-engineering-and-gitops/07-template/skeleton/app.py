from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os


SERVICE_NAME = "${{ values.name }}"
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8080"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok"}).encode())
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        payload = {"service": SERVICE_NAME, "message": "hello from golden path"}
        self.wfile.write(json.dumps(payload).encode())


if __name__ == "__main__":
    server = HTTPServer((HOST, PORT), Handler)
    print(f"Serving {SERVICE_NAME} on {HOST}:{PORT}")
    server.serve_forever()
