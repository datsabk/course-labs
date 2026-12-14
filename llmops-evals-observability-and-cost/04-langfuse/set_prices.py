"""Register illustrative local model prices in Langfuse via /api/public/models."""
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

ILLUSTRATIVE_MODELS = [
    {
        "modelName": "llama3.2:1b",
        "matchPattern": r"(?i)^llama3\.2:1b$",
        "unit": "TOKENS",
        "inputPrice": 0.0000002,   # $0.20 per 1M input tokens (illustrative)
        "outputPrice": 0.0000008,  # $0.80 per 1M output tokens (illustrative)
    },
    {
        "modelName": "qwen2.5:1.5b",
        "matchPattern": r"(?i)^qwen2\.5:1\.5b$",
        "unit": "TOKENS",
        "inputPrice": 0.0000010,   # $1.00 per 1M input tokens (illustrative)
        "outputPrice": 0.0000040,  # $4.00 per 1M output tokens (illustrative)
    },
]


def load_dotenv(env_path: Path) -> None:
    """Populate unset environment variables from a local .env file."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def api_request(method: str, url: str, auth_header: str, body: dict | None = None) -> dict:
    """Send an authenticated JSON request to the Langfuse public API."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": auth_header}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    pub = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    sec = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
    if not pub or not sec:
        print("Missing LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY. Copy .env.example to .env.", file=sys.stderr)
        return 1

    token = base64.b64encode(f"{pub}:{sec}".encode("utf-8")).decode("ascii")
    auth_header = f"Basic {token}"

    try:
        existing = api_request("GET", f"{base_url}/api/public/models?limit=100", auth_header)
    except urllib.error.URLError as exc:
        print(f"Could not reach Langfuse at {base_url}: {exc}", file=sys.stderr)
        return 1

    custom_names = {
        m.get("modelName")
        for m in existing.get("data", [])
        if not m.get("isLangfuseManaged", False)
    }

    for model_def in ILLUSTRATIVE_MODELS:
        name = model_def["modelName"]
        if name in custom_names:
            print(f"Already defined: {name}")
            continue
        created = api_request("POST", f"{base_url}/api/public/models", auth_header, model_def)
        in_per_m = model_def["inputPrice"] * 1_000_000
        out_per_m = model_def["outputPrice"] * 1_000_000
        print(f"Created model price: {created.get('modelName', name)} (${in_per_m:.2f}/1M in, ${out_per_m:.2f}/1M out)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
