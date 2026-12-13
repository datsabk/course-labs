"""Flags lines of timeline.md and postmortem.md for your review. A flag is a question, not a verdict.

  python3 review.py      # draft.sh runs it last; run it again after each edit

Accuracy, against out/events.txt, the record both drafts were made from:
  NO SOURCE      a time, but no event ID such as [E04] in the line: which event says so?
  UNKNOWN ID     an event ID that is not in the event list: invented
  TIME DIFFERS   a time that is not the time of any event the line cites
  NOT IN RECORD  a number, such as 49.62 or 11, that the event list never holds: copied
                 wrong, or worked out by the model (check the sum yourself)
  NOT CITED      events no timeline line cites: fine if they add nothing, but look
  NO SECTION     a heading of template.md that postmortem.md does not have
Blame:
  BLAME?         a word that judges a person, such as forgot or careless
  PERSON?        a person as the subject, such as someone or the engineer
It reads only, and saves its list to out/review.txt. Lines that start with > (the
DRAFT line) are skipped. Python standard library only.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
EVENT = re.compile(r"^E(\d+) \d{4}-\d{2}-\d{2}T(\d{2}:\d{2}:\d{2})Z \S+ ?(.*)$")
TIME = re.compile(r"(?<!\d)(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?!\d)")  # 14:05 or 14:04:47
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
ID = re.compile(r"\bE(\d{1,3})\b")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
BLAME = re.compile(r"\b(?:forg[eo]t\w*|careless\w*|should(?:n't| not)? have|human error|mistakes?|mistaken\w*"
                   r"|blam(?:e|es|ed|ing)|neglect\w*|negligen\w*|sloppy|oversight|accidental\w*|fault of"
                   r"|did(?:n't| not) (?:check|test|notice)\w*)\b", re.I)
PERSON = re.compile(r"\b(?:someone|somebody|whoever|he|she|his|her|engineer|developer|operator)\b", re.I)
ME = re.compile(r"(?<![\w'])I(?![\w'])")  # a capital I on its own
WIDTH = 100


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def unique(words):
    seen = []
    for w in words:
        if w.lower() not in seen:
            seen.append(w.lower())
    return seen


def accuracy(line, times):
    """Flags for the times and event IDs in one line of a draft."""
    flags = []
    found = TIME.findall(DATE.sub(" ", line))
    ids = sorted({int(n) for n in ID.findall(line)})
    unknown = [f"E{i:02d}" for i in ids if i not in times]
    known = [i for i in ids if i in times]
    if unknown:
        flags.append(("UNKNOWN ID", f"{', '.join(unknown)} is not in out/events.txt"))
    if found and not ids:
        flags.append(("NO SOURCE", f"{', '.join(found)} without an event ID: which event says so?"))
    for t in found if known else []:
        if not any(times[i].startswith(t) for i in known):
            cited = ", ".join(f"E{i:02d} ({times[i]}Z)" for i in known)
            flags.append(("TIME DIFFERS", f"{t} is not the time of {cited}"))
    return flags


def numbers(line, known):
    """Numbers of two or more digits, or with a decimal point, that the record never holds."""
    plain = ID.sub(" ", TIME.sub(" ", DATE.sub(" ", line)))
    return unique(n for n in NUMBER.findall(plain) if (len(n) >= 2 or "." in n) and n not in known)


def blame(line):
    flags = []
    judged = unique(m.group(0) for m in BLAME.finditer(line))
    people = unique([m.group(0) for m in PERSON.finditer(line)] + ME.findall(line))
    if judged:
        flags.append(("BLAME?", f"{', '.join(judged)}: judges a person, not the system"))
    if people:
        flags.append(("PERSON?", f"{', '.join(people)}: is a person the subject? Rewrite it around the system"))
    return flags


def main():
    events = os.path.join(OUT, "events.txt")
    if not os.path.isfile(events):
        sys.exit("FAILED: no out/events.txt: run ./draft.sh first")
    times, texts = {}, []
    for line in read(events).splitlines():
        m = EVENT.match(line)
        if m:
            times[int(m.group(1))] = m.group(2)
            texts.append(m.group(3))
    record = DATE.sub(" ", " ".join(texts))
    known = set(NUMBER.findall(TIME.sub(" ", record)))

    out = [f"== review: timeline.md and postmortem.md, against out/events.txt ({len(times)} events)"]
    total = 0
    for name in ("timeline.md", "postmortem.md"):
        path = os.path.join(HERE, name)
        if not os.path.isfile(path):
            out.append(f"{name}: not found: run ./draft.sh")
            continue
        draft, cited = read(path), set()
        for n, line in enumerate(draft.splitlines(), 1):
            text = line.strip()
            if not text or text.startswith(">"):
                continue
            cited |= {int(i) for i in ID.findall(text)}
            flags = accuracy(text, times)
            added = numbers(text, known)
            if added:
                flags.append(("NOT IN RECORD", f"{', '.join(added)}: copied wrong, or worked out by the model?"))
            flags += blame(text)
            if flags:
                out.append(f"{name + ':' + str(n):<18}{text if len(text) <= WIDTH else text[:WIDTH - 1] + '…'}")
                out += [f"{'':<18}{tag:<15}{why}" for tag, why in flags]
                total += len(flags)
        if name == "timeline.md":
            missed = [f"E{i:02d}" for i in sorted(times) if i not in cited]
            if missed:
                out.append(f"{name:<18}{'NOT CITED':<15}{' '.join(missed)}: fine if they add nothing, but look")
                total += 1
        else:
            have = {l.strip().lower() for l in draft.splitlines() if l.startswith("## ")}
            for heading in [l.strip() for l in read(os.path.join(HERE, "template.md")).splitlines()
                            if l.startswith("## ")]:
                if not any(h.startswith(heading.lower()) for h in have):  # "## Causes:" counts too
                    out.append(f"{name:<18}{'NO SECTION':<15}{heading} is in template.md but not in the draft")
                    total += 1
    out.append(f"== {total} flags. A flag is a question, not a verdict: read the line against out/events.txt, "
               "edit the draft, then run python3 review.py again")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "review.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))
    print("saved to out/review.txt")


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit(__doc__)
    main()
