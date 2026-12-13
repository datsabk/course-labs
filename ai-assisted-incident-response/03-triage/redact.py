"""Redaction rules for the evidence bundle: the six rules of lesson 7, plus one for JSON.

  python3 redact.py < sample.log      # as in lesson 7: prints the redacted text
  from redact import redact           # as bundle.py does: text, counts = redact(text)

Each rule replaces a sensitive value with a label that names its kind, such as
[EMAIL], so the line keeps its meaning. The order matters: the connection-string
rule runs before the email rule, which would otherwise read "pass@host" as an
address. Patterns only catch the shapes they know, so still skim the result.
Python standard library only.
"""
import re
import sys
from collections import Counter

LABEL = re.compile(r"\[[A-Z]+\]")


def ip_label(match):  # allow-list: keep kind's pod network, which ties a line to a pod
    ip = match.group()
    return ip if ip.startswith("10.244.") else "[IP]"


RULES = [
    (re.compile(r"\bbearer\s+[\w.~+/=-]+", re.I), "Bearer [TOKEN]"),
    (re.compile(r"(password|passwd|secret|api_key|token)=[^\s&]+", re.I), r"\1=[SECRET]"),
    # the JSON form, {"password":"..."}, which the key=value rule above never sees
    (re.compile(r'("(?:password|passwd|secret|api_key|token)"\s*:\s*)"[^"]*"', re.I), r'\1"[SECRET]"'),
    (re.compile(r"(://[^:/\s]+:)[^@\s]+@"), r"\1[PASSWORD]@"),
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[EMAIL]"),
    (re.compile(r"\b\d(?:[ -]?\d){12,18}\b"), "[CARD]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), ip_label),
]


def redact(text):
    """Return the redacted text and a Counter of the labels used, such as {"[IP]": 1}."""
    counts = Counter()
    for pattern, label in RULES:
        def swap(match, label=label):
            new = label(match) if callable(label) else match.expand(label)
            if new != match.group():  # an allow-listed value is kept and not counted
                counts[LABEL.search(new).group()] += 1
            return new
        text = pattern.sub(swap, text)
    return text, counts


if __name__ == "__main__":
    cleaned, _ = redact(sys.stdin.read())
    sys.stdout.write(cleaned)
