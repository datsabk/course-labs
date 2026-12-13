"""The capstone drill: a surprise fault, timed from the moment it goes in until users recover.

  python3 drill.py ai       # drill.sh runs this after its checks
  python3 drill.py no-ai    # the same, but the AI summary stays hidden: you triage by hand

The stopwatch records four laps, each measured from the moment the fault goes in (T+0:00):
  detect    a page alert (severity=page) for namespace shop fires: its startsAt in Alertmanager
  summary   the summariser appends a FIRING entry to ../04-alerts/summaries.log
  diagnose  you type the fault that your evidence confirms: errors, slow, oom, env or image
  recover   the start of the first 30 seconds in which fewer than 5% of loadgen's orders
            fail and at least 95% of checkout's answers take 0.5 s or less (watch.py)

The drill changes the cluster once, to inject the fault with ../04-alerts/break.sh: the fix
is yours. It appends one line per drill to results.txt, and its laps to
../05-postmortem/notes.txt for the postmortem. Python standard library only.
"""
import os
import random
import select
import subprocess
import sys
import time

from watch import SUMMARIES, WINDOW, healthy, new_summary, now, page_alerts, sample, window

HERE = os.path.dirname(os.path.abspath(__file__))
BREAK = os.path.join(HERE, "..", "04-alerts", "break.sh")
NOTES = os.path.join(HERE, "..", "05-postmortem", "notes.txt")
RESULTS = os.path.join(HERE, "results.txt")
FAULTS = {  # the menu of ../04-alerts/break.sh: each one makes a page alert fire
    "errors": "payment failed half of all charges (FAIL_PERCENT=50)",
    "slow": "payment waited 0.7 s on every charge (DELAY_MS=700)",
    "oom": "cart's memory limit was cut to 32Mi, below its 40 MiB price cache",
    "env": "checkout's PAYMENT_URL lost its http://, so checkout exited at start-up",
    "image": "payment's image tag python:3.14.11-slimm does not exist",
}
POLL = 5                 # seconds between looks at the cluster
DETECT_LIMIT = 15 * 60   # no page after this long: something in the lab is broken
DRILL_LIMIT = 60 * 60


def stamp(t):
    return f"{t:%Y-%m-%dT%H:%M:%SZ}"


def clock(seconds):
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


def span(a, b):
    """m:ss from a to b, or '-' when either lap never came."""
    return clock((b - a).total_seconds()) if a and b else "-"


def compare():
    """Average time from detect to diagnose, per mode, over every drill in results.txt."""
    by_mode = {}
    with open(RESULTS, encoding="utf-8") as f:
        for line in f:
            row = dict(part.split("=", 1) for part in line.split()[1:] if "=" in part)
            try:
                d = [int(x) * 60 + int(y) for x, y in (row["detect"].split(":"), row["diagnose"].split(":"))]
            except (KeyError, ValueError):
                continue  # no diagnosis in that drill
            by_mode.setdefault(row.get("mode", "?"), []).append(d[1] - d[0])
    print("== detect to diagnose, over all your drills in results.txt")
    for mode, times in sorted(by_mode.items()):
        label = f"{len(times)} drill" + ("s," if len(times) > 1 else ",")
        print(f"  {mode:<6} {label:<10} average {clock(sum(times) / len(times))}")


def main(mode):
    firing = page_alerts()
    if firing is None:
        sys.exit("FAILED: Alertmanager did not answer: look at kubectl get pods -n monitoring")
    if firing:
        sys.exit(f"FAILED: {firing[0][0]} is still firing from before: wait until ../04-alerts/show-alerts.sh "
                 "shows no alerts, then start the drill")
    offset = os.path.getsize(SUMMARIES) if os.path.isfile(SUMMARIES) else 0  # only newer summaries count
    fault = random.choice(sorted(FAULTS))
    t0 = now()
    run = subprocess.run(["bash", BREAK, fault], capture_output=True, text=True)  # its output names the fault
    if run.returncode != 0:
        sys.exit("FAILED: the fault did not go in:\n" + run.stdout + run.stderr)

    def t(moment):  # T+3:05 (14:05:11Z): time since the fault, and the clock time in UTC
        return f"T+{span(t0, moment)} ({moment:%H:%M:%S}Z)"

    def lap(moment):
        return f"T+{span(t0, moment)}" if moment else "-"

    print(f"== {t(t0)} a surprise fault is in, and the stopwatch runs ({mode} drill)")
    print("Wait for the page, as on a real shift: it usually comes within about 3 minutes.")
    print("Keep this terminal open and work in a second one. Ctrl+C stops the drill; the fault stays in.")

    t_detect = t_summary = t_diag = t_recover = None
    alert, wrong, samples, reading, last_beat = "?", 0, [], True, time.time()
    while t_recover is None:
        if (now() - t0).total_seconds() > (DRILL_LIMIT if t_detect else DETECT_LIMIT):
            sys.exit(f"FAILED: stopped at {t(now())}: " + ("no recovery yet" if t_detect else
                     "no page alert: look at ../04-alerts/show-alerts.sh") + ". The fault is still in: "
                     "run ../01-lab-setup/reset.sh")
        if t_detect is None:
            found = page_alerts() or []
            if found:
                alert, started = min(found, key=lambda a: a[1] or now())
                seen = now()
                t_detect = started if started and t0 <= started <= seen else seen
                print(f"== {t(t_detect)} DETECT: {alert} is firing, and you are paged")
                print("Triage in your second terminal. When your evidence confirms the cause, type it here")
                print("and press Enter: errors, slow, oom, env or image")
        if t_summary is None:
            found = new_summary(offset)
            if found:
                t_summary = now()
                if mode == "ai":
                    print(f"== {t(t_summary)} AI SUMMARY of {found[0]}, from ../04-alerts/summaries.log:")
                    for line in found[1]:
                        print("   " + line)
                else:
                    print(f"== {t(t_summary)} an AI summary was written: hidden in a --no-ai drill")
        if t_detect is not None:  # recovery only counts after the page
            s, w = sample(), None
            if s:
                samples.append(s)
                w = window(samples, t_detect)
                if w and healthy(w):
                    t_recover = w[0]
                    break
            if time.time() - last_beat >= 60:
                last_beat = time.time()
                what = ("checkout or loadgen has no ready pod" if s is None else "not enough orders seen yet"
                        if w is None else f"{int(w[2])} of {int(w[1])} orders failed, {int(w[4])} of "
                        f"{int(w[3])} checkout answers took 0.5 s or less")
                print(f"   {t(now())} still watching the orders: in the last {WINDOW} s, {what}")
        if not reading:
            time.sleep(POLL)
            continue
        ready, _, _ = select.select([sys.stdin], [], [], POLL)  # wait for a typed line, at most POLL s
        if not ready:
            continue
        line = sys.stdin.readline()
        if not line:  # no terminal to read from: keep timing, take no input
            reading = False
            continue
        answer = line.strip().lower()
        if answer not in FAULTS:
            if answer:
                print("   type one of: errors, slow, oom, env, image")
        elif t_detect is None:
            print("   no page yet: wait for the alert, as on a real shift")
        elif t_diag is not None:
            print("   your diagnosis is already in: fix the fault; the drill watches the orders")
        elif answer == fault:
            t_diag = now()
            print(f"== {t(t_diag)} DIAGNOSE: {answer} is right. Fix it as the commander decides;")
            print("   the drill watches loadgen's orders and stops when users recover")
        else:
            wrong += 1
            print(f"   {t(now())} {answer} is not the fault: check your evidence again. The clock keeps running.")

    print(f"== {t(t_recover)} RECOVER: from here, loadgen's orders were answered again")
    print(f"== drill over. The fault was {fault}: {FAULTS[fault]}")
    guesses = f"{wrong} wrong guess" + ("" if wrong == 1 else "es")
    print(f"  detect      {lap(t_detect):<8} {alert} fired: the page")
    print(f"  AI summary  {lap(t_summary):<8} " + ("in ../04-alerts/summaries.log" if t_summary else "not seen"))
    print(f"  diagnose    {lap(t_diag):<8} " + (f"you named it, after {guesses}" if t_diag
                                                 else "not entered: users recovered first"))
    print(f"  recover     {lap(t_recover):<8} the first healthy {WINDOW} s of orders began")
    print(f"  stages: fault to detect {span(t0, t_detect)}, detect to diagnose {span(t_detect, t_diag)}, "
          f"diagnose to recover {span(t_diag, t_recover)}")

    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write(f"{stamp(t0)} mode={mode} fault={fault} detect={span(t0, t_detect)} summary={span(t0, t_summary)} "
                f"diagnose={span(t0, t_diag)} recover={span(t0, t_recover)} wrong={wrong}\n")
    laps = [f"{stamp(t0)} drill.sh injected a surprise fault: ../04-alerts/break.sh {fault}, {FAULTS[fault]}"]
    if t_diag:
        laps.append(f"{stamp(t_diag)} drill.sh: the diagnosis {fault} was entered")
    laps.append(f"{stamp(t_recover)} drill.sh: users recovered: from here, under 5% of orders failed for {WINDOW} s")
    with open(NOTES, "a", encoding="utf-8") as f:
        f.write("\n".join(laps) + "\n")
    print("saved: one line in results.txt, and the laps in ../05-postmortem/notes.txt")
    compare()
    print("Next: run ../01-lab-setup/reset.sh, wait for the RESOLVED entry in ../04-alerts/summaries.log,")
    print("then draft the postmortem with ../05-postmortem/draft.sh")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("ai", "no-ai"):
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except KeyboardInterrupt:
        sys.exit("\ndrill stopped. The fault is still in: run ../01-lab-setup/reset.sh")
