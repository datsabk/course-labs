"""shop-demo with the Pyroscope SDK, for the 07-pyroscope lab (lesson 20, Continuous Profiling with Pyroscope).

This file runs the shop from 01-lab-setup unchanged: docker-compose.yml mounts ../01-lab-setup/shop-demo read-only
at /shop and puts that folder on PYTHONPATH, so "import app" loads its app.py. Before the shop starts, one call
turns on continuous CPU profiling:
  pyroscope.configure() starts the SDK's sampler on a background thread. sample_rate times a second it copies the
  call stack of the thread that is running Python code and holds the GIL (the defaults oncpu=True and
  gil_only=True), and every 10 seconds (upload_interval) it pushes what it collected to the Pyroscope server.
The SDK is not fork-safe after configure(). This server uses threads, not forked processes, so one call is enough.

Settings (environment variables): PYROSCOPE_SERVER_ADDRESS (default http://pyroscope:4040) and
PYROSCOPE_SAMPLE_RATE (default 100), plus the shop's own PORT and LOG_FILE (see ../01-lab-setup/README.md).
"""
import os

import pyroscope

import app as shop  # /shop/app.py from 01-lab-setup: the shop, its VERSION and main()


def start_profiling():
    pyroscope.configure(
        application_name="shop-demo",  # becomes the service_name label: the Service you pick in the UI
        server_address=os.environ.get("PYROSCOPE_SERVER_ADDRESS", "http://pyroscope:4040"),
        sample_rate=int(os.environ.get("PYROSCOPE_SAMPLE_RATE", "100")),  # stack samples per second
        tags={"version": shop.VERSION},  # extra labels on every profile: keep them few and low-cardinality
    )


if __name__ == "__main__":
    start_profiling()
    shop.main()  # 01-lab-setup's start-up: the log line "shop-demo started", then the HTTP server on PORT
