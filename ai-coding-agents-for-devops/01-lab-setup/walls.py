"""walls.py: the walls around the course's coding agent (Python standard library only).

agent.py asks the model what to do; this file decides what is allowed. The walls are code, not instructions in a
prompt, so they hold even when the model ignores its rules:

- every path must stay inside one folder (symlinks are followed before the test);
- Makefiles, AGENTS.md and hidden files (.git, .github ...) are never written;
- the only command is `make <target>` for a target in ALLOWED_TARGETS, with no shell;
- checks run with an empty HOME and KUBECONFIG=/dev/null, so they find no credentials and reach no cluster.

    python3 agent.py --self-test     proves each wall in a throwaway folder, without the model
"""
import difflib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ALLOWED_TARGETS = ("check", "lint", "template", "validate", "test")
# make also reads "makefile" and "GNUmakefile", so all spellings are protected (compared in lower case).
PROTECTED = ("makefile", "gnumakefile", "agents.md")
MAX_FILE = 20000        # characters the agent may read or write in one file
MAX_OUTPUT = 4000       # characters of check output sent back to the model
CHECK_TIMEOUT = 180     # seconds for one make target


class Refused(Exception):
    """An action the walls do not allow. The reason goes back to the model."""


class Workspace:
    """The one folder the agent may work in."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.home = tempfile.mkdtemp(prefix="agent-home-")    # an empty HOME for the checks
        self.changed = []
        self.writes = 0                                       # changes so far, to spot a stuck loop

    def path(self, rel, writing=False):
        if not isinstance(rel, str) or not rel.strip():
            raise Refused("give a path relative to the folder")
        full = (self.root / rel).resolve()
        if full != self.root and self.root not in full.parents:
            raise Refused(f"{rel} is outside the folder")
        parts = full.relative_to(self.root).parts
        if writing and (not parts or parts[-1].lower() in PROTECTED or any(p.startswith(".") for p in parts)):
            raise Refused(f"{rel} is protected: the agent may not edit the rules, the checks or hidden files")
        return full

    def list_files(self):
        files = [str(p.relative_to(self.root)) for p in sorted(self.root.rglob("*"))
                 if p.is_file() and not any(s.startswith(".") for s in p.relative_to(self.root).parts)]
        return "\n".join(files) or "(no files)"

    def read_file(self, rel):
        full = self.path(rel)
        if not full.is_file():
            raise Refused(f"{rel} does not exist")
        return full.read_text(encoding="utf-8", errors="replace")[:MAX_FILE]

    def write_file(self, rel, content, ask=False, show=True):
        full = self.path(rel, writing=True)
        if not isinstance(content, str) or len(content) > MAX_FILE:
            raise Refused(f"content must be text of at most {MAX_FILE} characters")
        old = full.read_text(encoding="utf-8", errors="replace") if full.is_file() else ""
        if old == content:
            return f"{rel} is unchanged"
        if show:
            diff = difflib.unified_diff(old.splitlines(True), content.splitlines(True), "a/" + rel, "b/" + rel)
            print("".join(line if line.endswith("\n") else line + "\n" for line in diff), end="")
        if ask and input("apply this change? [y/N] ").strip().lower() != "y":
            return f"the person refused this change to {rel}"
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")
        self.writes += 1
        if rel not in self.changed:
            self.changed.append(rel)
        return f"wrote {rel} ({len(content.splitlines())} lines)"

    def run_check(self, target):
        if target not in ALLOWED_TARGETS:
            raise Refused(f"{target!r} is not an allowed check; use one of: {', '.join(ALLOWED_TARGETS)}")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.home,
               "KUBECONFIG": os.devnull, "LANG": "C.UTF-8"}
        try:
            run = subprocess.run(["make", target], cwd=self.root, env=env, capture_output=True,
                                 text=True, timeout=CHECK_TIMEOUT)
        except subprocess.TimeoutExpired:
            return f"make {target} timed out after {CHECK_TIMEOUT} s"
        out = (run.stdout + run.stderr).strip()[-MAX_OUTPUT:]
        return f"make {target}: exit code {run.returncode}\n{out}"

    def close(self):
        shutil.rmtree(self.home, ignore_errors=True)


def self_test():
    """Prove each wall holds, in a throwaway folder, without asking the model anything."""
    root = Path(tempfile.mkdtemp(prefix="agent-selftest-"))
    (root / "Makefile").write_text('.PHONY: check\ncheck:\n\t@echo "KUBECONFIG=$$KUBECONFIG"\n', encoding="utf-8")
    ws = Workspace(root)
    tests = [
        ("writes a file inside the folder", lambda: ws.write_file("demo.yaml", "replicas: 2\n", show=False),
         "wrote demo.yaml"),
        ("refuses a path outside the folder", lambda: ws.write_file("../escape.txt", "x\n"), Refused),
        ("refuses to read outside the folder", lambda: ws.read_file("/etc/hosts"), Refused),
        ("refuses to edit the Makefile", lambda: ws.write_file("Makefile", "check:\n"), Refused),
        ("refuses a check that is not allowed", lambda: ws.run_check("deploy"), Refused),
        ("runs make check with no kubeconfig", lambda: ws.run_check("check"), f"KUBECONFIG={os.devnull}"),
    ]
    passed = 0
    for label, action, expected in tests:
        try:
            result = action()
            ok, detail = isinstance(expected, str) and expected in result, result
        except Refused as reason:
            ok, detail = expected is Refused, str(reason)
        passed += ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + ("" if ok else f" (got: {detail})"))
    ws.close()
    shutil.rmtree(root, ignore_errors=True)
    print(f"agent self-test: {passed} of {len(tests)} guard checks passed")
    return 0 if passed == len(tests) else 1
