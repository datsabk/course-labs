"""Turns what triage.sh collected into one evidence bundle: redact, trim and label.

  python3 bundle.py shop cart out/cart    # reads out/cart/raw/, writes out/cart/bundle.txt

The layout is the context bundle of lesson 4: one labelled block per source, times
in UTC, and a last line that names what is left out. Every raw file is redacted
first (redact.py, the rules of lesson 7); then each block is trimmed, and the whole
bundle must fit the BUDGET. Python standard library only.
"""
import glob
import json
import os
import sys
from collections import Counter

from redact import redact

BUDGET = 12000                 # characters: about 3,000 tokens at 4 characters a token
EVENT_LINES = 20               # the newest events of each pod
DESCRIBE_LINES = 60            # per pod, after the cut at Conditions
LOG_STEPS = (40, 20, 10, 5)    # the newest lines of each log run; fewer while over BUDGET
DROP = ("Container ID:", "Image ID:")  # long hashes: many tokens, no clue


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().rstrip("\n")


def template(rs):
    """The settings that most often break a pod, from a ReplicaSet's pod template."""
    out = {}
    for c in rs["spec"]["template"]["spec"].get("containers", []):
        name = f"container {c['name']}"
        out[f"{name} image"] = c.get("image", "")
        out[f"{name} command"] = " ".join(c.get("command", []))
        for env in c.get("env", []):
            out[f"{name} env {env['name']}"] = env.get("value", "(set from a reference)")
        for kind in ("limits", "requests"):
            for resource, value in c.get("resources", {}).get(kind, {}).items():
                out[f"{name} {kind}.{resource}"] = value
    return out


def changes(app, path):
    """Recent changes: the Deployment's newest revisions, and what the newest one changed.

    Every change to a Deployment's pod template makes a new ReplicaSet, numbered by
    the annotation deployment.kubernetes.io/revision, so comparing the newest two
    ReplicaSets shows the latest change and when it was made.
    """
    items = json.loads(read(path)).get("items", [])
    mine = [rs for rs in items
            if any(o.get("kind") == "Deployment" and o.get("name") == app
                   for o in rs["metadata"].get("ownerReferences", []))]

    def revision(rs):
        return int(rs["metadata"].get("annotations", {}).get("deployment.kubernetes.io/revision", "0"))

    mine.sort(key=lambda rs: (revision(rs), rs["metadata"]["creationTimestamp"]), reverse=True)
    lines = [f"revision {revision(rs)}: created {rs['metadata']['creationTimestamp']}, "
             f"pods: {rs.get('status', {}).get('replicas', 0)}" for rs in mine[:3]]
    if len(mine) < 2:
        return lines + ["no earlier revision: the pod template has not changed since the Deployment was created"]
    new, old = template(mine[0]), template(mine[1])
    diff = [f"changed in revision {revision(mine[0])}: {key}: {old.get(key, '(none)')} -> {new.get(key, '(none)')}"
            for key in sorted(set(old) | set(new)) if old.get(key) != new.get(key)]
    return lines + (diff or ["no difference in image, command, env or resources between the newest two"])


def describe(text):
    """kubectl describe up to Conditions: after it come volumes, tolerations and events."""
    out, keep, count = [], True, 0
    for line in text.splitlines():
        if line.startswith("Name:"):  # a new pod starts
            keep, count = True, 0
            if out:
                out.append("")
        elif line.startswith("Conditions:"):
            keep = False
        if keep and count < DESCRIBE_LINES and not line.strip().startswith(DROP):
            out.append(line)
            count += 1
    return out


def fold(lines):
    """Fold runs of the same message (timestamps aside) into one line with a count."""
    runs = []  # [first line, message, count, last timestamp]
    for line in lines:
        stamp, _, message = line.partition(" ")
        if runs and message and runs[-1][1] == message:
            runs[-1][2] += 1
            runs[-1][3] = stamp
        else:
            runs.append([line, message, 1, stamp])
    return [first if n == 1 else f"{first}   (same line x{n}, last at {stamp})" for first, _, n, stamp in runs]


def block(title, lines):
    return [f"=== {title} ==="] + (lines or ["(empty)"]) + [""]


def build(ns, app, texts, pods, log_lines):
    events_note = f"newest {EVENT_LINES}"
    out = [f"=== CONTEXT BUNDLE v1 | {ns}/{app} | times in UTC | collected {texts['collected-at.txt']} ===",
           "AGE and LAST SEEN are relative to the collection time.", ""]
    out += block(f"RECENT CHANGES | ReplicaSets of deployment/{app}, newest first", texts["changes"])
    out += block(f"POD STATUS | kubectl get pods -n {ns}", texts["pods.txt"].splitlines())
    out += block(f"POD DETAILS | kubectl describe pod -l app={app} | cut at Conditions, IDs dropped",
                 describe(texts["describe.txt"]))
    for pod in pods:
        events = texts[f"events-{pod}.txt"].splitlines()
        if len(events) > EVENT_LINES + 1:  # keep the header line and the newest events
            events = events[:1] + events[-EVENT_LINES:]
        out += block(f"EVENTS | kubectl events --for pod/{pod} | {events_note}", events)
        for run, flag in (("previous", " --previous"), ("current", "")):
            log = fold(texts[f"logs-{run}-{pod}.txt"].splitlines())
            kept = log[-log_lines:]
            out += block(f"LOGS | {pod}, {run} run | kubectl logs{flag} --timestamps | "
                         f"{len(kept)} of {len(log)} lines", kept)
    out.append("Not included: alerts, metrics, and the logs of other apps.")
    return "\n".join(out) + "\n"


def main(ns, app, folder):
    raw = os.path.join(folder, "raw")
    texts, counts = {}, Counter()
    for path in sorted(glob.glob(os.path.join(raw, "*.txt"))):
        texts[os.path.basename(path)], found = redact(read(path))  # redact before anything else
        counts.update(found)
    changed, found = redact("\n".join(changes(app, os.path.join(raw, "replicasets.json"))))
    counts.update(found)
    texts["changes"] = changed.splitlines()
    pods = sorted(name[len("events-"):-len(".txt")] for name in texts if name.startswith("events-"))

    for log_lines in LOG_STEPS:
        bundle = build(ns, app, texts, pods, log_lines)
        if len(bundle) <= BUDGET:
            break
    else:  # still too big with the fewest log lines: cut the end, and say so
        bundle = bundle[:BUDGET] + f"\n[bundle cut at {BUDGET} characters]\n"

    path = os.path.join(folder, "bundle.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(bundle)
    total = sum(counts.values())
    if total:
        kinds = ", ".join(f"{label} x{n}" for label, n in sorted(counts.items()))
        print(f"redacted: {total} value{'s' if total > 1 else ''} ({kinds})")
    else:
        print("redacted: no value matched a rule (skim the bundle anyway)")
    print(f"bundle: {path}, {len(bundle):,} characters, about {len(bundle) // 4:,} tokens "
          f"(budget {BUDGET:,} characters)")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
