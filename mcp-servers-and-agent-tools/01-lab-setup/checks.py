#!/usr/bin/env python3
"""Checks for the MCP course lab. Python standard library only, so they also run before ../.venv exists.

    python3 checks.py port-free 9090       exit 0 when nothing on this machine listens on 127.0.0.1:9090
    python3 checks.py prometheus           Prometheus is ready and every scrape target is up
    python3 checks.py model llama3.2:3b    the local model answers a test prompt that offers it one tool

setup.sh and check.sh call these. Each check prints what it found and exits 1 when something is wrong.
"""
import json
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PROMETHEUS = "http://127.0.0.1:9090"   # published by kind (kind-config.yaml), on this machine only
OLLAMA = "http://127.0.0.1:11434"      # Ollama's default address
PROMETHEUS_WAIT = 90                   # seconds to wait for the first scrapes after a fresh start
MODEL_TIMEOUT = 300                    # seconds: the first reply waits while the model loads into memory

# One harmless tool, described the way Ollama's /api/chat expects. Nothing runs it: the check only shows
# that Ollama accepts a tool list for this model and that the model answers.
TEST_TOOL = {
    "type": "function",
    "function": {
        "name": "list_nodes",
        "description": "List the names of the nodes in the lab Kubernetes cluster.",
        "parameters": {"type": "object", "properties": {}},
    },
}
TEST_PROMPT = "Which nodes does the lab cluster have? Use the list_nodes tool."


def get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def port_free(port):
    with socket.socket() as s:
        s.settimeout(2)
        busy = s.connect_ex(("127.0.0.1", port)) == 0
    if busy:
        print(f"port {port}: something on this machine already listens on 127.0.0.1:{port}")
        return 1
    print(f"port {port}: free")
    return 0


def prometheus():
    """Wait until Prometheus is ready and has scraped itself and both checkout pods, then report."""
    deadline = time.monotonic() + PROMETHEUS_WAIT
    last = "no answer yet"
    while time.monotonic() < deadline:
        try:
            ready = get(PROMETHEUS + "/-/ready").strip()
            body = get(PROMETHEUS + "/api/v1/query?" + urllib.parse.urlencode({"query": "up"}))
            results = json.loads(body)["data"]["result"]
            jobs = {}
            for series in results:               # up is 1 for a target scraped fine, 0 for a failed scrape
                jobs.setdefault(series["metric"].get("job", "?"), []).append(series["value"][1] == "1")
            up = sum(ok for oks in jobs.values() for ok in oks)
            pods = jobs.get("shop-pods", [])
            if jobs.get("prometheus") == [True] and len(pods) >= 2 and up == len(results):
                print(f"prometheus: {ready}")
                print(f"prometheus: {up} of {len(results)} targets up "
                      f"(job prometheus: 1, job shop-pods: {len(pods)})")
                return 0
            last = f"{up} of {len(results)} targets up so far"
        except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
            last = str(error)
        time.sleep(5)
    print(f"prometheus: not ready after {PROMETHEUS_WAIT} s ({last})")
    print("  look at: kubectl --context kind-lab -n monitoring get pods,svc   and   docker port lab-control-plane")
    return 1


def model(name):
    """Send one chat request with one tool. Ollama refuses the tool list if the model cannot use tools."""
    payload = {
        "model": name,
        "messages": [{"role": "user", "content": TEST_PROMPT}],
        "tools": [TEST_TOOL],
        "stream": False,                  # one complete reply
        "options": {"temperature": 0},    # the likeliest answer, not variety
    }
    request = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    print(f"model: asking {name} a test question with one tool (the first answer can take a minute)")
    start = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=MODEL_TIMEOUT) as response:
            message = json.loads(response.read())["message"]
    except urllib.error.HTTPError as error:
        print(f"model: Ollama answered HTTP {error.code}: {error.read().decode('utf-8', 'replace').strip()}")
        print(f"  a model that is not pulled: ollama pull {name}")
        print("  a model that cannot use tools: pick one tagged 'tools' in the Ollama library, then run")
        print("  MODEL=<name> ./setup.sh")
        return 1
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        print(f"model: no usable answer from Ollama at {OLLAMA} ({error})")
        print("  is Ollama running? Start the Ollama app, or run: ollama serve")
        return 1
    seconds = time.monotonic() - start
    calls = message.get("tool_calls") or []
    if calls:
        function = calls[0].get("function") or {}
        arguments = json.dumps(function.get("arguments") or {})
        print(f"model: replied in {seconds:.0f} s with a tool call: {function.get('name')} {arguments}")
    else:
        text = " ".join((message.get("content") or "").split())[:70]
        print(f"model: replied in {seconds:.0f} s with text, not a tool call: {text!r}")
        print("  that is fine for setup; small models do not always pick the tool")
    return 0


def main(argv):
    if len(argv) == 3 and argv[1] == "port-free" and argv[2].isdigit():
        return port_free(int(argv[2]))
    if len(argv) == 2 and argv[1] == "prometheus":
        return prometheus()
    if len(argv) == 3 and argv[1] == "model":
        return model(argv[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
