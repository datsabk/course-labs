"""Serve the sample app over HTTP on port 8080: every GET request gets the greeting and the app's version.

The same code as in 04-deploy. Start it from the 05-capstone folder with:  python -m app.server
The version comes from the APP_VERSION environment variable. The image sets it to the commit SHA it was built
from (see the Dockerfile); without it, the version is "dev".
"""

import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.greeting import greeting

PORT = 8080


def app_version():
    """The version this copy of the app runs: the commit SHA baked into the image, or "dev"."""
    return os.environ.get("APP_VERSION") or "dev"


def response_body(message=None, version=None):
    """The text every request gets back: the greeting on one line, then "version: " and the version."""
    message = greeting() if message is None else message
    version = app_version() if version is None else version
    return f"{message}\nversion: {version}\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = response_body().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def stop(signum, frame):
    """Docker stops a container with SIGTERM: exit at once instead of waiting to be killed."""
    sys.exit(0)


def main(port=PORT):
    signal.signal(signal.SIGTERM, stop)
    # 0.0.0.0: listen on every network interface inside the container, so Docker can forward the port to it.
    # compose.yaml publishes that port on 127.0.0.1 only, so on your laptop it stays private.
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"sample-app version {app_version()} listening on port {port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
