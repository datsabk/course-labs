"""Tests for app/server.py: the text the app answers with, and one real HTTP request (the same as in 04-deploy).

Run them from the 05-capstone folder:  python -m unittest discover -s tests -v
"""

import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from app.greeting import greeting
from app.server import Handler, response_body


class QuietHandler(Handler):
    def log_message(self, format, *args):
        # Keep the test output clean: don't print one access-log line per request.
        pass


class ResponseBodyTest(unittest.TestCase):
    def test_greeting_then_version(self):
        self.assertEqual(response_body("Hello", "abc123"), "Hello\nversion: abc123\n")

    def test_version_comes_from_app_version(self):
        with mock.patch.dict(os.environ, {"APP_VERSION": "abc123"}):
            self.assertTrue(response_body("Hello").endswith("version: abc123\n"))

    def test_version_defaults_to_dev(self):
        with mock.patch.dict(os.environ, clear=True):
            self.assertTrue(response_body("Hello").endswith("version: dev\n"))


class ServerTest(unittest.TestCase):
    def test_get_answers_with_greeting_and_version(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)  # port 0: any free port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            with mock.patch.dict(os.environ, {"APP_VERSION": "abc123"}):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as reply:
                    status, text = reply.status, reply.read().decode("utf-8")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(status, 200)
        self.assertEqual(text.splitlines(), [greeting(), "version: abc123"])


if __name__ == "__main__":
    unittest.main()
