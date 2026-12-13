"""Collects an incident's record into one event list, oldest first: out/events.txt.

  python3 collect.py            # the lab's own record (draft.sh runs it)
  python3 collect.py --sample   # the sample incident in sample/: no cluster needed

The sources, by the label each event gets in the list:
  alert       ../04-alerts/summaries.log: when each alert started and stopped firing,
              read from the raw alert Alertmanager sent (startsAt and endsAt)
  ai-summary  ../04-alerts/summaries.log: the summariser's three lines, a model's guess
  ai-triage   ../03-triage/out/APP/: when triage.sh collected evidence, and its H1, a guess
  note        notes.txt: what people saw, ran and decided (./note.sh adds a line)
  k8s         out/k8s-events.json, which draft.sh saves: the events of namespace shop.
              It keeps every Warning, and every ScalingReplicaSet, the event a Deployment
              writes each time it rolls out a change.

The incident is the newest FIRING entry in summaries.log. The list keeps what happened
from 15 minutes before that alert started firing (to catch the change behind it) to
10 minutes after it stopped. Every event gets an ID, such as E04, for the drafts to cite,
and every text is redacted with ../03-triage/redact.py first. Python standard library only.
"""
import glob
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "03-triage"))
from redact import redact  # noqa: E402  (the redaction rules of lesson 7)

BEFORE = timedelta(minutes=15)
AFTER = timedelta(minutes=10)
KEEP = {"ScalingReplicaSet"}  # Normal events worth keeping; every Warning is kept too
HEADER = re.compile(r"^=== (\S+) \| (FIRING|RESOLVED) \| (\S+) \| ?(.*)$")
NOTE = re.compile(r"^(\d{4}-\d{2}-\d{2}T)?(\d{2}:\d{2}(?::\d{2})?)Z\s+(.+)$")  # 2026-…T10:47:05Z or 10:47Z
SOURCES = "alert = Prometheus via Alertmanager; ai-summary and ai-triage = a model's guess; " \
          "note = written by a person; k8s = a Kubernetes event"


def parse(text):
    """'2026-12-13T14:04:47.512Z' -> a UTC datetime; None for no time or Go's zero time."""
    if not text or str(text).startswith("0001-"):
        return None
    try:
        return datetime.strptime(str(text)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def entries(path):
    """The entries of summaries.log: header fields, summary lines and the raw alert."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    found = []
    for line in lines:
        head = HEADER.match(line)
        if head:
            written, status, name, labels = head.groups()
            found.append({"written": parse(written), "status": status, "name": name, "labels": labels,
                          "lines": [], "raw": [], "in_raw": False})
        elif not found:
            continue
        elif line.startswith("--- raw alert"):
            found[-1]["in_raw"] = True
        elif found[-1]["in_raw"]:
            found[-1]["raw"].append(line)
        elif line.strip() and not line.startswith("--- "):
            found[-1]["lines"].append(line.strip())
    for e in found:
        try:
            e["raw"] = json.loads("\n".join(e["raw"]) or "{}")
        except ValueError:  # an entry cut short: keep the header and the summary lines
            e["raw"] = {}
    return found


def incident(found):
    """(alert name, started firing, stopped firing or None) of the newest FIRING entry."""
    firing = [e for e in found if e["status"] == "FIRING"]
    if not firing:
        return None
    last = firing[-1]
    start = parse(last["raw"].get("startsAt")) or last["written"]
    ends = [parse(e["raw"].get("endsAt")) or e["written"] for e in found
            if e["status"] == "RESOLVED" and e["name"] == last["name"]]
    ends = [t for t in ends if t and t > start]
    return last["name"], start, min(ends) if ends else None


def from_summaries(found):
    events = []
    for e in found:
        if e["status"] == "FIRING":
            summary = e["raw"].get("annotations", {}).get("summary", "")
            start = parse(e["raw"].get("startsAt"))
            if start:
                events.append((start, "alert", f"{e['name']} started firing ({e['labels']})"
                                               + (f": {summary}" if summary else "")))
            events.append((e["written"], "ai-summary", f"AI summary of {e['name']}: " + " | ".join(e["lines"])))
        else:
            events.append((parse(e["raw"].get("endsAt")) or e["written"], "alert", f"{e['name']} stopped firing"))
    return events


def from_notes(path, day):
    """Lines that start with a UTC time; a time without a date is on the alert's day."""
    events = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            m = NOTE.match(line.strip())
            if not m:
                if line.strip():
                    print(f"skipped notes.txt line {n}: it does not start with a UTC time, such as 10:47Z")
                continue
            date, clock, text = m.groups()
            events.append((parse((date or day) + (clock if len(clock) == 8 else clock + ":00")), "note", text))
    return events


def from_k8s(path):
    with open(path, encoding="utf-8") as f:
        items = json.load(f).get("items", [])
    events = []
    for e in items:
        if e.get("type") != "Warning" and e.get("reason") not in KEEP:
            continue
        when = parse(e.get("firstTimestamp") or e.get("eventTime") or e.get("metadata", {}).get("creationTimestamp"))
        obj = e.get("involvedObject") or {}
        count = e.get("count") or (e.get("series") or {}).get("count") or 1
        last = parse(e.get("lastTimestamp"))
        more = f" (x{count}, last at {last:%H:%M:%S}Z)" if count > 1 and last else ""
        events.append((when, "k8s", f"{e.get('type', '?')} {e.get('reason', '?')} "
                                    f"{obj.get('kind', '?').lower()}/{obj.get('name', '?')}: "
                                    f"{(e.get('message') or '').strip()}{more}"))
    return events


def from_triage(folder):
    events = []
    for stamp in sorted(glob.glob(os.path.join(folder, "out", "*", "raw", "collected-at.txt"))):
        run = os.path.dirname(os.path.dirname(stamp))
        with open(stamp, encoding="utf-8") as f:
            when = parse(f.read().strip())
        h1 = ""
        if os.path.isfile(os.path.join(run, "answer.txt")):
            with open(os.path.join(run, "answer.txt"), encoding="utf-8") as f:
                h1 = next((l.strip().strip("*# ") for l in f if re.match(r"^[\s*#]*H1\b", l)), "")
        events.append((when, "ai-triage", f"triage.sh collected evidence for {os.path.basename(run)}"
                                          + (f"; the model's {h1}" if h1 else "")))
    return events


def main(sample):
    src = os.path.join(HERE, "sample") if sample else None
    summaries = os.path.join(src, "summaries.log") if sample else os.path.join(HERE, "..", "04-alerts", "summaries.log")
    notes = os.path.join(src or HERE, "notes.txt")
    k8s = os.path.join(src, "k8s-events.json") if sample else os.path.join(HERE, "out", "k8s-events.json")
    if not os.path.isfile(summaries):
        sys.exit("FAILED: no ../04-alerts/summaries.log: get an alert summary first (lesson 13), "
                 "or run ./draft.sh --sample")
    found = entries(summaries)
    if not incident(found):
        sys.exit("FAILED: no FIRING entry in summaries.log: break the app and wait for a summary, "
                 "or run ./draft.sh --sample")
    name, start, end = incident(found)
    begin, stop = start - BEFORE, (end or datetime.now(timezone.utc)) + AFTER

    events = from_summaries(found)
    if os.path.isfile(notes):
        events += from_notes(notes, f"{start:%Y-%m-%dT}")
    if os.path.isfile(k8s):
        try:
            events += from_k8s(k8s)
        except ValueError:
            print("skipped the Kubernetes events: out/k8s-events.json is not valid JSON")
    if not sample:
        events += from_triage(os.path.join(HERE, "..", "03-triage"))
    events = sorted({e for e in events if e[0] and begin <= e[0] <= stop})  # by time, then source, then text

    lines, redacted, sources = [], Counter(), Counter()
    for i, (when, source, text) in enumerate(events, 1):
        clean, counts = redact(text)
        redacted.update(counts)
        sources[source] += 1
        lines.append(f"E{i:02d} {when:%Y-%m-%dT%H:%M:%SZ} {source:<10} {clean}")
    head = (f"=== EVENTS | incident {name} | {begin:%Y-%m-%dT%H:%M:%SZ} to {stop:%Y-%m-%dT%H:%M:%SZ} "
            "| UTC, oldest first ===")
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "events.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join([head, f"Sources: {SOURCES}"] + lines) + "\n")

    print(f"incident: {name}, firing from {start:%H:%M:%S}Z to "
          + (f"{end:%H:%M:%S}Z" if end else "now (not resolved yet)"))
    print(f"events: {len(lines)} in out/events.txt ({', '.join(f'{n} {s}' for s, n in sorted(sources.items()))}), "
          f"{sum(redacted.values())} values redacted")


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--sample"]):
        sys.exit(__doc__)
    main(sys.argv[1:] == ["--sample"])
