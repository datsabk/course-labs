"""Attach thumbs-up or thumbs-down user feedback to an existing Langfuse trace."""
import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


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


load_dotenv(BASE_DIR / ".env")

from langfuse import get_client  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Record thumbs-up or thumbs-down feedback on a trace.")
    parser.add_argument("--trace-id", required=True, help="Langfuse trace ID to score")
    parser.add_argument("--thumb", required=True, choices=["up", "down"], help="User rating: up or down")
    parser.add_argument("--comment", default="", help="Optional explanation from the user")
    args = parser.parse_args()

    if not os.environ.get("LANGFUSE_PUBLIC_KEY") or not os.environ.get("LANGFUSE_SECRET_KEY"):
        print("Missing LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY. Copy .env.example to .env.", file=sys.stderr)
        return 1

    langfuse = get_client()
    try:
        if not langfuse.auth_check():
            print("Langfuse auth_check() failed. Verify keys and LANGFUSE_BASE_URL in .env.", file=sys.stderr)
            return 1
    except Exception as exc:
        base_url = os.environ.get("LANGFUSE_BASE_URL", "http://127.0.0.1:3000")
        print(f"Could not reach Langfuse at {base_url}: {exc}", file=sys.stderr)
        return 1

    value = 1 if args.thumb == "up" else 0
    comment = args.comment or ("User clicked thumbs up" if value == 1 else "User clicked thumbs down")

    try:
        langfuse.create_score(
            trace_id=args.trace_id,
            name="user-feedback",
            value=value,
            data_type="BOOLEAN",
            comment=comment,
        )
    finally:
        langfuse.flush()

    print(f"Recorded user-feedback={value} ({args.thumb}) on trace {args.trace_id}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
