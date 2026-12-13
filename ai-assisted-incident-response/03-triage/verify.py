"""Checks the model's answer against the evidence bundle it was given, claim by claim.

  python3 verify.py out/cart    # reads answer.txt and bundle.txt there, writes verify.txt

For each hypothesis (H1, H2, H3) it prints the claim, then:
  FOUND          the bundle line, with its block and line number, that holds the quoted evidence
  NO EVIDENCE    the model quoted no line, or its quote is not in the bundle (invented or changed)
  NOT IN BUNDLE  names and numbers in the claim, such as 32Mi or PAYMENT_URL, that the bundle
                 never mentions: the model added them
  check          the command the model suggested, and whether it only reads
FOUND only means the line exists: you still decide whether it supports the claim.
It runs no command and changes nothing. Python standard library only.
"""
import os
import re
import sys

HYPOTHESIS = re.compile(r"^[\s*#>-]*H([1-9])\b[\s*]*[:.)-]?[\s*]*(.*)$")       # H1: ..., **H1:** ...
FIELD = re.compile(r"^[\s*>-]*(evidence|rules it out|check|missing)[\s*]*:[\s*]*(.*)$", re.I)
QUOTE = re.compile(r'"([^"]+)"|“([^”]+)”')                      # "..." or curly quotes
NO_QUOTE = re.compile(r"\bno(t in)? evidence\b", re.I)
SHELL = re.compile(r"[|;&>`]|\$\(")                 # pipes, chains and redirects: more than one command
READS = {"get", "describe", "logs", "events", "top", "explain"}
TAKES_VALUE = {"-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user", "-s", "--server"}
WORDS = re.compile(r"[^\w.\-/]+")                   # a word keeps letters, digits, _ . - and /
WIDTH = 100                                         # longer bundle lines are shortened on screen


def parse(answer):
    """The hypotheses in the answer (claim, evidence, check), and its Missing line."""
    hypotheses, missing, current = [], "", None
    for line in answer.splitlines():
        head = HYPOTHESIS.match(line)
        if head:
            current = {"n": head.group(1), "claim": head.group(2).strip(" *"), "evidence": None, "check": ""}
            hypotheses.append(current)
            continue
        field = FIELD.match(line)
        if field:
            key, value = field.group(1).lower(), field.group(2).strip(" *")
            if key == "missing":
                missing, current = value, None
            elif current and key == "evidence" and current["evidence"] is None:
                current["evidence"] = value
            elif current and key == "check" and not current["check"]:
                current["check"] = value.strip(" `")
        elif current and not current["claim"] and line.strip():
            current["claim"] = line.strip(" *")  # the claim came on the line after "H1:"
    return hypotheses, missing


def quotes_in(evidence):
    """(cited block, quoted lines) from 'Evidence: [BLOCK] "line"'. No quotes: none given."""
    text, block = evidence.strip(), ""
    if text.startswith("[") and "]" in text:
        end = text.index("]")
        block, text = text[1:end].split("|")[0].strip().upper(), text[end + 1:].strip()
    text = re.sub(r"\s*\([^()]*\)$", "", text)  # a note in brackets after the quote
    if NO_QUOTE.search(text) and '"' not in text:
        return block, []
    if len(text) > 1 and text[0] in "\"“" and text[-1] in "\"”":
        return block, [text[1:-1]]  # one quote, which may hold quotes of its own, as events do
    found = [a or b for a, b in QUOTE.findall(text)]
    return block, found or ([text] if text else [])


def load_bundle(path):
    """The bundle's lines, and the block each one sits in, such as POD DETAILS."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    lines, blocks, name = text.splitlines(), [], ""
    for line in lines:
        if line.startswith("=== ") and line.endswith(" ==="):
            name = line[4:-4].split("|")[0].strip()
            blocks.append(None)  # a block's title is a label, not evidence
        else:
            blocks.append(name)
    return text, lines, blocks


def norm(text):
    return " ".join(text.split()).lower()


def pattern(part):
    """A quote part as a search that may not start or stop inside a word or number,
    so that "Exit Code: 1" does not match "Exit Code: 137"."""
    p = re.escape(part)
    if part[0].isalnum():
        p = "(?<![a-z0-9])" + p
    if part[-1].isalnum():
        p += "(?![a-z0-9])"
    return re.compile(p)


def find(quote, lines, blocks):
    """The index of the first bundle line that holds the quote, or None.

    Spaces and capitals do not count, and a quote shortened with "..." matches when
    all its parts are on one line. A quote that runs over lines matches up to 3 lines.
    """
    parts = [pattern(norm(p)) for p in re.split(r"\.\.\.|…", quote) if len(norm(p)) >= 3]
    if not parts:
        return None
    for i, line in enumerate(lines):
        if blocks[i] is not None and all(p.search(norm(line)) for p in parts):
            return i
    for i in range(len(lines)):
        window = " ".join(l for l, b in zip(lines[i:i + 3], blocks[i:i + 3]) if b is not None)
        if blocks[i] is not None and all(p.search(norm(window)) for p in parts):
            return i
    return None


def added_details(claim, bundle):
    """Names and numbers in the claim that appear nowhere in the bundle.

    A word with a digit, such as 32Mi, 137 or a pod name, must be a whole word of the
    bundle, so 143 is not found inside a timestamp. A word with an _ or an inner
    capital, such as PAYMENT_URL or OOMKilled, may differ in capitals and dashes.
    """
    tokens = {t.strip(".-/").lower() for t in WORDS.split(bundle)}
    squashed = re.sub(r"[\s-]", "", bundle.lower())
    added = []
    for word in WORDS.split(claim):
        word = word.strip(".-/")
        if len(word) < 2 or re.fullmatch(r"H[1-9]", word) or word in added:
            continue
        if re.search(r"\d", word):
            known = word.lower() in tokens
        elif re.search(r"_|.[A-Z]", word):
            known = word.lower().replace("-", "") in squashed  # OOM-killed is OOMKilled
        else:
            continue
        if not known:
            added.append(word)
    return added


def check_kind(command):
    """Whether the suggested check only reads, or changes something."""
    if not command:
        return "no check given"
    plain = re.sub(r"<[^<>\s]*>", "NAME", command)  # placeholders such as <pod-name>
    if SHELL.search(plain):
        return "joins commands with | ; & or >: read every part first"
    words = plain.split()
    if words[0] != "kubectl":
        return "not kubectl: look it up before you run it"
    i, verb = 1, ""
    while i < len(words):
        if words[i].startswith("-"):
            i += 2 if words[i] in TAKES_VALUE else 1
            continue
        verb = words[i]
        break
    sub = words[i + 1] if i + 1 < len(words) else ""
    if verb in READS or (verb == "rollout" and sub in ("status", "history")):
        return "read-only: run it yourself"
    return "CHANGES THE CLUSTER: not a check, the commander decides"


def short(text):
    return text if len(text) <= WIDTH else text[:WIDTH - 1] + "…"


def main(folder):
    with open(os.path.join(folder, "answer.txt"), encoding="utf-8") as f:
        hypotheses, missing = parse(f.read())
    bundle, lines, blocks = load_bundle(os.path.join(folder, "bundle.txt"))
    if not hypotheses:
        sys.exit(f"FAILED: no H1, H2 or H3 line in {folder}/answer.txt: read it yourself, "
                 "or run ./triage.sh again")

    out = [f"== {len(hypotheses)} claims in {folder}/answer.txt, checked against {folder}/bundle.txt"]
    with_evidence = 0
    for h in hypotheses:
        out.append(f"H{h['n']}  {h['claim']}")
        cited, quotes = quotes_in(h["evidence"] or "")
        hits = 0
        if not quotes:
            out.append("    NO EVIDENCE    the model quoted no line: a guess until you find one")
        for quote in quotes:
            i = find(quote, lines, blocks)
            if i is None:
                out.append(f'    NO EVIDENCE    "{short(quote)}" is not in the bundle: invented or changed')
                continue
            hits += 1
            where = f"[{blocks[i]}] line {i + 1}"
            if cited and cited != blocks[i].upper():
                where += f" (cited as [{cited}])"
            out.append(f"    FOUND          {where}: {short(lines[i].strip())}")
        with_evidence += hits > 0
        added = added_details(h["claim"], bundle)
        if added:
            out.append(f"    NOT IN BUNDLE  {', '.join(added)}: the model added these, check them")
        out.append(f"    check          {h['check'] or '-'}  ->  {check_kind(h['check'])}")

    guesses = len(hypotheses) - with_evidence
    out.append(f"== {with_evidence} of {len(hypotheses)} claims have an evidence line in the bundle, "
               f"{guesses} NO EVIDENCE")
    out.append("FOUND means the line exists. Read it: does it say what the claim says?")
    if missing:
        out.append(f"the model says this is missing: {missing}")
    with open(os.path.join(folder, "verify.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))
    print(f"saved to {folder}/verify.txt")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
