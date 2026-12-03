"""Lab 04: get structured JSON output from a local LLM.

Reads one support email and asks the model for three fields, name, date and
priority, as JSON that code can use. --format chooses how strictly you ask:

    schema  (default) send schema.json in "format": Ollama constrains the reply to that shape
    json    send "format": "json": the reply is valid JSON, but the keys are up to the model
    none    only ask for JSON in the prompt: the reply may not be JSON at all

Whatever the mode, the script parses the reply with json.loads and checks it
against the Ticket class with pydantic. If the check fails, it retries once,
sending the error message back to the model, and then stops with a clear error.

Run (with the Ollama container from 01-ollama-setup running):
    python3 extract.py samples/email1.txt
    python3 extract.py samples/email1.txt --format json
    python3 extract.py samples/email1.txt --format none
    python3 extract.py samples/email2.txt      # the email has no exact date: look at the date
    python3 extract.py --print-schema          # the schema pydantic generates from Ticket
"""
import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Literal

import requests
from pydantic import BaseModel, ValidationError

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
DEFAULT_MODEL = "llama3.2:3b"
SCHEMA_FILE = Path(__file__).with_name("schema.json")
MAX_ATTEMPTS = 2                        # the first try plus one retry with the error message
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection
SHOW_CHARS = 300                        # how much of each raw reply to print

SYSTEM_PROMPT = ("You extract facts from customer support emails. "
                 "Reply with one JSON object and nothing else.")


class Ticket(BaseModel):
    """The typed result the rest of a program would use."""
    name: str                                    # who wrote the email
    date: datetime.date                          # when the problem happened
    priority: Literal["low", "medium", "high"]   # only these three values are accepted


def load_schema():
    """Read schema.json: the JSON schema sent to Ollama in the "format" field."""
    try:
        return json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"Error: {SCHEMA_FILE.name} is not valid JSON ({error}). Undo your last edit.")


def build_prompt(email, schema):
    """The user message: the task, the schema as text (Ollama's docs advise it), then the email."""
    return ("Fill in the fields of this JSON schema from the support email below.\n\n"
            f"JSON schema:\n{json.dumps(schema, indent=2)}\n\n"
            f"Email:\n{email}")


def ask(model, messages, fmt, read_timeout):
    """Send the chat to /api/chat and return the reply text, message.content."""
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0},    # extraction wants the likeliest answer, not variety
    }
    if fmt is not None:
        payload["format"] = fmt           # "json", or a JSON schema as a dictionary
    response = requests.post(f"{OLLAMA_URL}/api/chat", json=payload,
                             timeout=(CONNECT_TIMEOUT, read_timeout))
    if not response.ok:
        try:
            reason = response.json().get("error", response.text)
        except ValueError:
            reason = response.text
        raise RuntimeError(f"Ollama answered HTTP {response.status_code}: {reason}")
    return response.json()["message"]["content"]


def check(text):
    """Parse the reply and validate it. Return (Ticket, None), or (None, what is wrong)."""
    try:
        data = json.loads(text)                   # step 1: is it JSON at all?
    except json.JSONDecodeError as error:
        return None, f"not valid JSON: {error}"
    try:
        return Ticket.model_validate(data), None  # step 2: the right fields with the right types?
    except ValidationError as error:
        problems = []
        for item in error.errors():
            where = ".".join(str(part) for part in item["loc"]) or "reply"
            problems.append(f"{where}: {item['msg']}")
        return None, "; ".join(problems)


def shorten(text):
    """One line, at most SHOW_CHARS characters, for printing a raw reply."""
    line = " ".join(text.split())
    return line if len(line) <= SHOW_CHARS else line[:SHOW_CHARS - 3] + "..."


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract name, date and priority from a support email as JSON.")
    parser.add_argument("email", nargs="?", help="a text file with one email, for example samples/email1.txt")
    parser.add_argument("--format", choices=["schema", "json", "none"], default="schema",
                        help='schema: send schema.json (default); json: send "json"; none: ask in the prompt only')
    parser.add_argument("--model", default=DEFAULT_MODEL, help="model name exactly as `ollama list` shows it")
    parser.add_argument("--timeout", type=float, default=120,
                        help="seconds to wait for each reply (the read timeout); default 120")
    parser.add_argument("--print-schema", action="store_true",
                        help="print the JSON schema pydantic generates from the Ticket class, then exit")
    args = parser.parse_args()

    if args.print_schema:
        print(json.dumps(Ticket.model_json_schema(), indent=2))
        return 0
    if not args.email:
        parser.error("give an email file, for example: python3 extract.py samples/email1.txt")

    try:
        email = Path(args.email).read_text(encoding="utf-8")
    except OSError as error:
        print(f"Error: cannot read {args.email}: {error.strerror}")
        return 1
    schema = load_schema()
    fmt = {"schema": schema, "json": "json", "none": None}[args.format]
    print(f"Reading {args.email} with {args.model}, format: {args.format}")

    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_prompt(email, schema)}]
    problem = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            reply = ask(args.model, messages, fmt, args.timeout)
        except requests.exceptions.Timeout:
            print(f"Error: no reply from Ollama within {args.timeout:g} seconds. Try again, or raise --timeout.")
            return 1
        except requests.exceptions.ConnectionError:
            print(f"Error: cannot connect to Ollama at {OLLAMA_URL}.")
            print("Is the container running? In 01-ollama-setup run: docker compose up -d")
            return 1
        except RuntimeError as error:
            print(f"Error: {error}")
            return 1

        print(f"attempt {attempt}: model replied: {shorten(reply)}")
        ticket, problem = check(reply)
        if ticket is not None:
            print(f"attempt {attempt}: valid")
            print(repr(ticket))
            return 0
        print(f"attempt {attempt}: invalid: {problem}")
        if attempt < MAX_ATTEMPTS:
            # The retry: show the model its own reply and exactly what was wrong with it.
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                             f"That reply was rejected: {problem}. "
                             "Reply again with only the corrected JSON object."})

    print(f"Error: no valid result after {MAX_ATTEMPTS} attempts. Last problem: {problem}")
    print("If you edited schema.json, it no longer matches the Ticket class in extract.py.")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:                     # Ctrl+C while waiting for a reply
        print()
        sys.exit(130)
