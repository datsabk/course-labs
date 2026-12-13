"""HTTP checks for check.sh, using only Python's standard library.

  python3 checks.py prometheus http://127.0.0.1:9090   # ready, shop targets up, Alertmanager found
  python3 checks.py model llama3.2:3b                   # one short test prompt to Ollama

Each check prints what it found and exits with 0 when it passed, 1 when not.
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
SHOP_APPS = ["cart", "checkout", "loadgen", "payment"]
TEST_PROMPT = "Reply with one short sentence saying that the incident lab model is ready."


def get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode()


def query(base, promql):
    url = base + "/api/v1/query?" + urllib.parse.urlencode({"query": promql})
    return json.loads(get(url))["data"]["result"]


def check_prometheus(base):
    deadline = time.time() + 30
    while True:  # /-/ready answers 503 while Prometheus starts, then 200
        try:
            print("prometheus:", get(base + "/-/ready").strip())
            break
        except OSError:
            if time.time() > deadline:
                print("prometheus: no answer on", base)
                return False
            time.sleep(1)
    deadline = time.time() + 120
    while True:  # a new pod is scraped within one scrape interval (15 s)
        try:
            up = query(base, 'up{namespace="shop"}')
        except OSError:
            up = []
        # a set: while a pod is being replaced, the old and the new one can both be up
        ok = sorted({r["metric"].get("app", "?") for r in up if r["value"][1] == "1"})
        if ok == SHOP_APPS:
            break
        if time.time() > deadline:
            print(f"prometheus: only {len(ok)} of {len(SHOP_APPS)} shop targets up: {', '.join(ok) or 'none'}")
            return False
        time.sleep(5)
    print(f"prometheus: {len(ok)} of {len(SHOP_APPS)} shop targets up ({', '.join(ok)})")
    found = query(base, "sum(prometheus_notifications_alertmanagers_discovered)")
    count = int(float(found[0]["value"][1])) if found else 0
    print(f"prometheus: sends alerts to {count} Alertmanager")
    return count >= 1


def check_model(model):
    body = json.dumps({"model": model, "prompt": TEST_PROMPT, "stream": False,
                       "options": {"temperature": 0, "num_predict": 40}}).encode()
    request = urllib.request.Request(OLLAMA + "/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
    print(f"model: asking {model} a test prompt (the first answer can take a minute)")
    start = time.time()
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            answer = json.loads(response.read().decode()).get("response", "").strip()
    except urllib.error.HTTPError as err:  # for example 404: the model is not pulled
        print(f"model: Ollama answered {err.code}: {err.read().decode().strip()}")
        return False
    except OSError as err:
        print("model: no answer from Ollama on port 11434:", err)
        return False
    if not answer:
        print("model: the reply was empty")
        return False
    print(f"model: {model} replied in {time.time() - start:.0f} s: {answer.splitlines()[0][:100]}")
    return True


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "prometheus":
        sys.exit(0 if check_prometheus(sys.argv[2].rstrip("/")) else 1)
    if len(sys.argv) == 3 and sys.argv[1] == "model":
        sys.exit(0 if check_model(sys.argv[2]) else 1)
    sys.exit(__doc__)
