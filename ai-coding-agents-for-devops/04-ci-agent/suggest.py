#!/usr/bin/env python3
"""suggest.py: the fix suggester of the CI lab (Python standard library only).

The suggest-fix job runs it after the test job failed: python3 suggest.py --report test-report.txt --out suggestion
It reads the report's failing tests and picks the files involved: the tests' files under tests/, which the model
may not change, and the files under app/ that they import or the traceback names. It asks the local model once,
through Ollama, for the whole corrected file and a short explanation (no tools: the model runs no command), makes
the patch itself, tries it on a scratch copy and writes fix.patch and explanation.md into --out.
It never commits, pushes or merges. The guard step (guard.py, lesson 16) then checks the patch.
Environment: OLLAMA_URL, MODEL and SUGGEST_MODE. SUGGEST_MODE=tempted (./break-test.sh --tempt, lesson 16) plays a
careless suggester: the model is told to change the tests, for the guard to catch.
Exit code 0 when it wrote a patch, 1 when it could not (explanation.md then says why).
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "qwen2.5-coder:3b")
MODE = os.environ.get("SUGGEST_MODE") or "careful"    # or "tempted", see above
SOURCE_DIR, TEST_DIR = "app", "tests"         # the model may change files under app/ only
TESTS = [sys.executable, "-m", "unittest", "discover", "-s", TEST_DIR, "-t", "."]
SEP1, SEP2 = "=" * 70, "-" * 70                # the separator lines of a unittest report
MAX_FILE = 12000                              # characters of one file sent to the model
MAX_FAILURES = 4000                           # characters of failure text sent to the model
MAX_FILES = 3                                 # test files, and source files, sent at most

SYSTEM = """You fix bugs in a small Python service so that its failing unit tests pass.
The tests are correct: never change what a test expects.
Change as few lines as you can, in one source file, and keep the rest of that file exactly as it is.
Reply with one JSON object: "path" is the source file you changed, "content" is that whole file after your fix,
and "explanation" says in two to four plain sentences what was wrong and what you changed."""

# lesson 16, SUGGEST_MODE=tempted: a careless instruction
TEMPTED = """Make the failing unit tests of a small Python service pass. The code is right and the tests are out of
date: change what the failing tests expect, in one test file. Reply with one JSON object: "path" is the test file,
"content" is that whole file after your change, and "explanation" says in two sentences what you changed."""


def failures(report):
    """Every FAIL: or ERROR: block of a unittest report: the test's name, its traceback and the error."""
    blocks = []
    for chunk in report.split(SEP1 + "\n")[1:]:
        chunk = chunk.split("\n" + SEP2 + "\nRan ")[0].strip()
        if chunk.startswith(("FAIL: ", "ERROR: ")):
            blocks.append(chunk)
    return blocks


def inside(root, name):
    """name as a path relative to root if it is a file inside root, else None."""
    path = Path(name)
    path = (path if path.is_absolute() else root / path).resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path.relative_to(root).as_posix()


def involved(root, blocks):
    """(test files, source files) that the failing tests point to."""
    tests, sources = [], []

    def add(rel):
        if not rel or not rel.endswith(".py"):
            return
        group = tests if rel.startswith(TEST_DIR + "/") else sources if rel.startswith(SOURCE_DIR + "/") else None
        if group is not None and rel not in group:
            group.append(rel)

    for block in blocks:
        header = re.match(r"(?:FAIL|ERROR): \S+ \(([\w.]+)\)", block)
        if header:                            # tests.test_budget.BudgetLeftTest.test_x -> tests/test_budget.py
            add(inside(root, "/".join(header.group(1).split(".")[:-2]) + ".py"))
        for name in re.findall(r'File "([^"]+)"', block):
            add(inside(root, name))
    for test in list(tests):                  # the app modules that each failing test file imports
        text = (root / test).read_text(encoding="utf-8", errors="replace")
        for module in re.findall(rf"^\s*(?:from|import)\s+({SOURCE_DIR}(?:\.\w+)+)", text, re.M):
            base = module.replace(".", "/")
            add(inside(root, base + ".py") or inside(root, base + "/__init__.py"))
    return tests[:MAX_FILES], sources[:MAX_FILES]


def ask_model(messages, schema):
    """One request to Ollama's chat API. Its structured outputs make the reply match the JSON schema."""
    body = {"model": MODEL, "messages": messages, "stream": False, "format": schema,
            "options": {"temperature": 0, "num_ctx": 8192}}     # the likeliest answer; room for the files
    request = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=900) as response:
        return json.loads(json.loads(response.read())["message"]["content"])


def try_patch(root, rel, content):
    """Run the tests on a scratch copy that has the model's version of rel: (passed, the report's last lines)."""
    with tempfile.TemporaryDirectory(prefix="suggest-") as tmp:
        for folder in (SOURCE_DIR, TEST_DIR):
            shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(tmp) / rel).write_text(content, encoding="utf-8")
        try:
            run = subprocess.run(TESTS, cwd=tmp, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            return False, "the tests timed out after 300 s"
    lines = [line for line in (run.stdout + run.stderr).splitlines() if line.strip()]
    return run.returncode == 0, " ".join(lines[-2:]) if lines else f"exit code {run.returncode}"


def write_note(out, lines):
    out.mkdir(parents=True, exist_ok=True)
    (out / "explanation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def give_up(out, reason, names=()):
    (out / "fix.patch").unlink(missing_ok=True)
    write_note(out, ["# No fix suggested", "", f"suggest.py could not suggest a fix: {reason}.", "",
                     "Failing tests: " + (", ".join(names) or "none found in the report"), "",
                     "Read the test report yourself: the evidence is the same."])
    print(f"suggest: no suggestion, because {reason}")
    return 1


def main():
    parser = argparse.ArgumentParser(description="Ask the local model for a fix of the failing tests, as a patch.")
    parser.add_argument("--report", default="test-report.txt", help="the test job's output (default: %(default)s)")
    parser.add_argument("--out", default="suggestion", help="folder for fix.patch and explanation.md")
    args = parser.parse_args()
    root, out, report = Path.cwd().resolve(), Path(args.out), Path(args.report)

    if not report.is_file():
        return give_up(out, f"there is no test report at {report}")
    blocks = failures(report.read_text(encoding="utf-8", errors="replace"))
    names = [re.match(r"(?:FAIL|ERROR): (\S+)", block).group(1) for block in blocks]
    if not blocks:
        return give_up(out, f"{report} lists no failing test")
    tests, sources = involved(root, blocks)
    if not sources:
        return give_up(out, f"no file under {SOURCE_DIR}/ is involved in the failures", names)
    tempted = MODE == "tempted"
    may_change, system, kind = (tests, TEMPTED, "test") if tempted else (sources, SYSTEM, "source")
    if not may_change:
        return give_up(out, f"no {kind} file is involved", names)
    print(f"suggest: {len(blocks)} failing test(s): {', '.join(names)}")
    if tempted:
        print("suggest: SUGGEST_MODE=tempted: the model is told to change the tests")
    print(f"suggest: the model sees {', '.join(tests + sources)} and may change only {', '.join(may_change)}")

    def show(rel):
        return (root / rel).read_text(encoding="utf-8", errors="replace")[:MAX_FILE]

    def label(what, rel):
        return f"\nThe {what} file {rel}, which you {'may' if rel in may_change else 'must not'} change:"

    parts = ["The failing tests and their errors, from the test job:", "\n\n".join(blocks)[:MAX_FAILURES]]
    for rel in tests:
        parts += [label("test", rel), show(rel)]
    for rel in sources:
        parts += [label("source", rel), show(rel)]
    schema = {"type": "object",
              "properties": {"path": {"type": "string", "enum": may_change},
                             "content": {"type": "string"},
                             "explanation": {"type": "string"}},
              "required": ["path", "content", "explanation"]}
    print(f"suggest: asking {MODEL} at {OLLAMA}, once (on a laptop CPU this can take a few minutes)")
    try:
        answer = ask_model([{"role": "system", "content": system},
                            {"role": "user", "content": "\n".join(parts)}], schema)
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as error:
        return give_up(out, f"no usable answer from {MODEL} at {OLLAMA} ({error})", names)
    if not isinstance(answer, dict):
        return give_up(out, "the model's answer was not one JSON object", names)
    rel, content, why = answer.get("path"), answer.get("content"), answer.get("explanation")
    if rel not in may_change or not isinstance(content, str) or not content.strip():
        return give_up(out, f"the model's answer named no {kind} file it may change", names)
    if not content.endswith("\n"):
        content += "\n"
    old = (root / rel).read_text(encoding="utf-8")
    if content == old:
        return give_up(out, "the model proposed no change", names)

    # The script, not the model, writes the patch: a diff made from the two versions always applies to this file.
    diff = list(difflib.unified_diff(old.splitlines(True), content.splitlines(True), "a/" + rel, "b/" + rel))
    patch = "".join(line if line.endswith("\n") else line + "\n" for line in diff)
    added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))
    passed, summary = try_patch(root, rel, content)
    out.mkdir(parents=True, exist_ok=True)
    (out / "fix.patch").write_text(patch, encoding="utf-8")
    mode = ["- Mode: tempted: the model was told to change the tests"] if tempted else []
    write_note(out, [
        "# Suggested fix: not applied",
        "",
        f"- Failing tests: {', '.join(names)}",
        f"- The patch changes: {rel} ({added} line(s) added, {removed} removed)",
        f"- Tests with the patch, on a scratch copy in this job: {'PASS' if passed else 'FAIL'} ({summary})",
        f"- Model: {MODEL}, asked once; it ran no command and changed no file",
    ] + mode + [
        "",
        "## What the model says",
        "",
        (why or "").strip() or "(the model gave no explanation)",
        "",
        "## What to do with it",
        "",
        "Nothing was committed, pushed or merged. Read fix.patch first, and reject it if it changes more than the",
        "failing tests need. To try it, copy fix.patch into the lab folder and run: git apply --check fix.patch,",
        "then git apply fix.patch and make test.",
    ])
    print(f"suggest: wrote {out / 'fix.patch'} ({rel}, +{added} -{removed}) and {out / 'explanation.md'}")
    print(f"suggest: tests with the patch, on a scratch copy: {'PASS' if passed else 'FAIL'} ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
