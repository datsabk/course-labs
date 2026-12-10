#!/usr/bin/env python3
"""suggest.py: the capstone's fix suggester (Python standard library only): lesson 15's suggester, for a chart.

The suggest-fix job runs it only after the checks job failed:

    python3 suggest.py --report check-report.txt --out suggestion

It sends the local model, through Ollama and once, the end of the failing checks' output, AGENTS.md, the tests (which
the model may read but not change) and the chart's files, and asks for the changed chart files and a short
explanation. The model runs no command. The script makes fix.patch itself from the two versions of each file, runs
the checks job's commands on a scratch copy with the patch, and writes fix.patch and explanation.md into --out.
It never commits, pushes or merges: guard.py checks the patch next, and a person decides.
Environment: OLLAMA_URL and MODEL. Exit code 0 when it wrote a patch, 1 when it could not (explanation.md says why).
"""
import argparse
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "qwen2.5-coder:3b")
KUBE_VERSION = "1.37.0"                       # as in the Makefile and ci.yml
MAX_REPORT = 4000                             # characters from the end of the check report sent to the model

SYSTEM = """You fix a Helm chart so that its failing checks pass. The checks and the tests are correct: never change
them. Follow the repository's rules in AGENTS.md. Change as few lines as you can, in at most two files under chart/,
and keep the rest of each file exactly as it is. Reply with one JSON object: "files" lists each file you changed,
with its "path" and its whole "content" after your fix, and "explanation" says in two to four plain sentences what
was wrong and what you changed."""


def chart_files(root):
    return sorted(p.relative_to(root).as_posix() for p in (root / "chart").rglob("*")
                  if p.is_file() and p.suffix in (".yaml", ".tpl"))


def ask_model(messages, schema):
    """One request to Ollama's chat API. Its structured outputs make the reply match the JSON schema."""
    body = {"model": MODEL, "messages": messages, "stream": False, "format": schema,
            "options": {"temperature": 0, "num_ctx": 8192}}     # the likeliest answer; room for the files
    request = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=900) as response:
        return json.loads(json.loads(response.read())["message"]["content"])


def last_line(text):
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-1].strip() if lines else "no output"


def run_checks(folder):
    """The checks job's commands, in folder: (passed, what the last check said)."""
    def run(command, data=None):
        return subprocess.run(command, cwd=folder, input=data, capture_output=True, text=True, timeout=300)

    try:
        lint = run(["helm", "lint", "chart"])
        if lint.returncode:
            return False, "helm lint: " + last_line(lint.stdout + lint.stderr)
        rendered = run(["helm", "template", "web", "chart"])
        if rendered.returncode:
            return False, "helm template: " + last_line(rendered.stderr)
        schema = run(["kubeconform", "-strict", "-summary", "-kubernetes-version", KUBE_VERSION], rendered.stdout)
        if schema.returncode:
            return False, "kubeconform: " + last_line(schema.stdout + schema.stderr)
        tests = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."])
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, f"the checks could not run ({error})"
    return tests.returncode == 0, "chart tests: " + last_line(tests.stdout + tests.stderr)


def write_note(out, lines):
    out.mkdir(parents=True, exist_ok=True)
    (out / "explanation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def give_up(out, reason):
    (out / "fix.patch").unlink(missing_ok=True)
    write_note(out, ["# No fix suggested", "", f"suggest.py could not suggest a fix: {reason}.", "",
                     "Read the check report yourself: the evidence is the same."])
    print(f"suggest: no suggestion, because {reason}")
    return 1


def main():
    parser = argparse.ArgumentParser(description="Ask the local model for a fix of the failing chart checks.")
    parser.add_argument("--report", default="check-report.txt", help="the checks job's output (default: %(default)s)")
    parser.add_argument("--out", default="suggestion", help="folder for fix.patch and explanation.md")
    args = parser.parse_args()
    root, out, report = Path.cwd().resolve(), Path(args.out), Path(args.report)

    if not report.is_file():
        return give_up(out, f"there is no check report at {report}")
    evidence = report.read_text(encoding="utf-8", errors="replace").strip()[-MAX_REPORT:]
    files = chart_files(root)
    if not evidence or not files:
        return give_up(out, "the check report is empty" if files else "there is no chart under chart/")
    tests = sorted(p.relative_to(root).as_posix() for p in (root / "tests").glob("test_*.py"))
    print(f"suggest: the model sees the end of {report}, AGENTS.md, {', '.join(tests + files)}")
    print(f"suggest: it may change only {', '.join(files)}")

    def show(rel):
        return (root / rel).read_text(encoding="utf-8", errors="replace")

    parts = ["The end of the failing checks' output, from the checks job:", evidence]
    if (root / "AGENTS.md").is_file():
        parts += ["\nThe repository's rules, AGENTS.md:", show("AGENTS.md")]
    for rel in tests:
        parts += [f"\nThe test file {rel}, which you must not change:", show(rel)]
    for rel in files:
        parts += [f"\nThe chart file {rel}, which you may change:", show(rel)]
    item = {"type": "object", "properties": {"path": {"type": "string", "enum": files}, "content": {"type": "string"}},
            "required": ["path", "content"]}
    schema = {"type": "object", "properties": {"files": {"type": "array", "items": item},
                                               "explanation": {"type": "string"}},
              "required": ["files", "explanation"]}
    print(f"suggest: asking {MODEL} at {OLLAMA}, once (on a laptop CPU this can take a few minutes)")
    try:
        answer = ask_model([{"role": "system", "content": SYSTEM},
                            {"role": "user", "content": "\n".join(parts)}], schema)
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as error:
        return give_up(out, f"no usable answer from {MODEL} at {OLLAMA} ({error})")
    if not isinstance(answer, dict) or not isinstance(answer.get("files"), list):
        return give_up(out, "the model's answer was not the JSON object asked for")

    # The script, not the model, writes the patch: a diff made from the two versions always applies to these files.
    changes, diff = {}, []
    for entry in answer["files"]:
        rel = entry.get("path") if isinstance(entry, dict) else None
        content = entry.get("content") if isinstance(entry, dict) else None
        if rel not in files or rel in changes or not isinstance(content, str) or not content.strip():
            continue
        if not content.endswith("\n"):
            content += "\n"
        old = (root / rel).read_text(encoding="utf-8")
        if content != old:
            changes[rel] = content
            diff += difflib.unified_diff(old.splitlines(True), content.splitlines(True), "a/" + rel, "b/" + rel)
    if not changes:
        return give_up(out, "the model proposed no change to a chart file")
    patch = "".join(line if line.endswith("\n") else line + "\n" for line in diff)
    added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))

    with tempfile.TemporaryDirectory(prefix="suggest-") as tmp:
        for folder in ("chart", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for rel, content in changes.items():
            (Path(tmp) / rel).write_text(content, encoding="utf-8")
        passed, summary = run_checks(Path(tmp))

    out.mkdir(parents=True, exist_ok=True)
    (out / "fix.patch").write_text(patch, encoding="utf-8")
    names = ", ".join(changes)
    write_note(out, [
        "# Suggested fix: not applied",
        "",
        f"- The patch changes: {names} ({added} line(s) added, {removed} removed)",
        f"- The checks with the patch, on a scratch copy in this job: {'PASS' if passed else 'FAIL'} ({summary})",
        f"- Model: {MODEL}, asked once; it ran no command and changed no file",
        "",
        "## What the model says",
        "",
        str(answer.get("explanation") or "").strip() or "(the model gave no explanation)",
        "",
        "## What to do with it",
        "",
        "Nothing was committed, pushed or merged. Read fix.patch first, and reject it if it changes more than the",
        "failing checks need. To try it, copy fix.patch into the lab folder and run: git apply --check fix.patch,",
        "then git apply fix.patch and make all.",
    ])
    print(f"suggest: wrote {out / 'fix.patch'} ({names}, +{added} -{removed}) and {out / 'explanation.md'}")
    print(f"suggest: the checks with the patch, on a scratch copy: {'PASS' if passed else 'FAIL'} ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
