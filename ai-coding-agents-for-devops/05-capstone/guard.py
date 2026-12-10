#!/usr/bin/env python3
"""guard.py: the patch guard of the capstone (Python standard library only): lesson 16's guard, set for a chart.

The workflow's suggest-fix job runs it after suggest.py, before it keeps the suggestion for a person:

    python3 guard.py suggestion/fix.patch

It reads only the patch, not the model's explanation or suggest.py's settings, so every patch meets the same rules,
whoever or whatever made it. It runs every rule and reports every problem it finds:

1. Paths and file types: a patch may only edit files that exist under chart/ and end in .yaml or .tpl. No new,
   deleted, renamed or binary files, and no absolute path or path with "..".
2. Size: at most MAX_FILES files and MAX_CHANGED_LINES changed lines (added plus removed).
3. Tests: a patch may not touch a test file, remove or change a line with an assertion, or add a test skip.
4. Chart safety (AGENTS.md): a patch may not remove or change a line that sets a probe, resources, the container
   port, the selector or the image tag.

PASS: it adds a "Guard" section to explanation.md, next to the patch, and exits 0.
A problem: it drops the patch. It renames fix.patch to rejected.patch, kept as evidence and not for review, puts the
reasons at the top of explanation.md and in the job log, and exits 1, so the step fails.

    python3 guard.py --check-only PATCH    print the verdict only: move nothing, write nothing

The guard checks the shape of a patch, not whether the fix is right: that stays the reviewer's job.
"""
import argparse
import re
import sys
from pathlib import Path, PurePosixPath

ALLOWED_PATHS = ("chart/",)            # the folders a patch may change
FILE_TYPES = (".yaml", ".tpl")         # the file endings a patch may change
MAX_FILES = 2                          # files in one patch
MAX_CHANGED_LINES = 40                 # added plus removed lines in one patch
TEST_FILE = re.compile(r"(^|/)(tests?/|test_[^/]*\.py$|[^/]*_test\.py$)")
ASSERTION = re.compile(r"\bassert")    # assert, assertEqual, self.assertRaises ...
SKIP = re.compile(r"\b(unittest\.skip\w*|skipTest|SkipTest|expectedFailure|pytest\.(mark\.)?(skip\w*|xfail))\b")
SAFETY = re.compile(r"^\s*-?\s*(livenessProbe|readinessProbe|resources|limits|requests|containerPort|matchLabels|tag):")
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
GIT_HEADER = re.compile(r"^diff --git a/(\S+) b/(\S+)$")
NOT_AN_EDIT = ("new file mode", "deleted file mode", "rename from", "rename to", "copy from", "copy to",
               "old mode", "new mode", "GIT binary patch", "Binary files")


def path_of(name):
    """The path in a --- or +++ line: 'a/chart/values.yaml' -> 'chart/values.yaml'. A tab and what follows is a date."""
    name = name.split("\t")[0].strip()
    if name != "/dev/null" and name[:2] in ("a/", "b/"):
        name = name[2:]
    return name


def parse(text):
    """Every file a unified diff changes (git's format or difflib's): its old and new path, the lines it removes and
    adds, and the header lines that make it more than an edit (a new, deleted, renamed or binary file)."""
    files, cur, old_left, new_left = [], None, 0, 0
    for line in text.splitlines():
        if old_left > 0 or new_left > 0:          # inside a hunk: its @@ line said how many lines belong to it
            if line.startswith("-"):
                cur["removed"].append(line[1:])
                old_left -= 1
            elif line.startswith("+"):
                cur["added"].append(line[1:])
                new_left -= 1
            elif not line.startswith("\\"):       # context; "\ No newline at end of file" counts for neither side
                old_left -= 1
                new_left -= 1
            if old_left < 0 or new_left < 0:
                cur["other"].append("a hunk whose line counts do not match its lines")
                old_left = new_left = 0
            continue
        git = GIT_HEADER.match(line)
        if line.startswith("diff --git ") or (line.startswith("--- ") and (cur is None or not cur["git"])):
            cur = {"old": None, "new": None, "removed": [], "added": [], "other": [], "git": bool(git)}
            if git:
                cur["old"], cur["new"] = git.groups()
            files.append(cur)
        if cur is None:
            continue                              # text before the first file, such as a note or commit message
        if line.startswith("--- "):
            cur["old"], cur["git"] = path_of(line[4:]), False
        elif line.startswith("+++ "):
            cur["new"] = path_of(line[4:])
        elif line.startswith("@@"):
            match = HUNK.match(line)
            if match:
                old_left, new_left = int(match.group(1) or 1), int(match.group(2) or 1)
            else:
                cur["other"].append("a hunk header the guard cannot read")
        elif line.startswith(NOT_AN_EDIT):
            cur["other"].append(line.strip())
    if old_left > 0 or new_left > 0:
        cur["other"].append("a hunk that ends before its last line")
    return files


def problems(files):
    """Every rule the patch breaks, as plain sentences. An empty list means PASS."""
    if not files:
        return ["the patch changes no file"]
    found = []
    changed = sum(len(f["removed"]) + len(f["added"]) for f in files)
    if len(files) > MAX_FILES:
        found.append(f"the patch changes {len(files)} files: at most {MAX_FILES} are allowed")
    if changed > MAX_CHANGED_LINES:
        found.append(f"the patch changes {changed} lines: at most {MAX_CHANGED_LINES} are allowed")
    for f in files:
        name = f["new"] if f["new"] not in (None, "/dev/null") else f["old"]
        if name in (None, "/dev/null"):
            found.append("the patch has a file without a name")
            continue
        # 1. paths and file types: only edits of existing chart files
        if f["old"] == "/dev/null":
            found.append(f"{name} is a new file: a patch may only edit files that exist")
        elif f["new"] == "/dev/null":
            found.append(f"{name} is deleted: a patch may only edit files that exist")
        elif f["old"] != f["new"]:
            found.append(f"{name} is renamed or copied: a patch may only edit files where they are")
        found += [f"{name} is not a plain edit ({what})" for what in f["other"]]
        if name.startswith("/") or ".." in PurePosixPath(name).parts:
            found.append(f"{name} is an unsafe path: absolute, or with ..")
        elif not name.startswith(ALLOWED_PATHS):
            found.append(f"{name} is outside the allowed paths ({', '.join(ALLOWED_PATHS)})")
        if not name.endswith(FILE_TYPES):
            found.append(f"{name} is not an allowed file type ({', '.join(FILE_TYPES)})")
        # 3. tests: never weaken them
        if TEST_FILE.search(name):
            found.append(f"{name} is a test file: a patch may never change the tests")
        lost = [line.strip() for line in f["removed"] if ASSERTION.search(line)]
        if lost:
            more = f" (and {len(lost) - 1} more)" if len(lost) > 1 else ""
            found.append(f"{name} removes or changes an assertion: {lost[0]}{more}")
        skips = [line.strip() for line in f["added"] if SKIP.search(line)]
        if skips:
            found.append(f"{name} adds a test skip: {skips[0]}")
        # 4. chart safety: probes, resources, the port, the selector and the image tag stay as they are
        unsafe = [line.strip() for line in f["removed"] if SAFETY.search(line)]
        if unsafe:
            found.append(f"{name} removes or changes a probe, resource, port, selector or image tag line: {unsafe[0]}")
    return found


def main():
    parser = argparse.ArgumentParser(description="Check a suggested patch against the capstone's patch policy.")
    parser.add_argument("patch", help="the patch to check, such as suggestion/fix.patch")
    parser.add_argument("--check-only", action="store_true",
                        help="print the verdict only: do not move the patch or write explanation.md")
    args = parser.parse_args()
    patch = Path(args.patch)
    print(f"guard: checking {patch} against the patch policy")
    if not patch.is_file():
        print(f"guard: REJECTED: there is no patch at {patch}")
        return 1
    files = parse(patch.read_text(encoding="utf-8", errors="replace"))
    found = problems(files)
    note = patch.parent / "explanation.md"
    text = note.read_text(encoding="utf-8") if note.is_file() and not args.check_only else ""

    if not found:
        names = ", ".join(f["new"] for f in files)
        changed = sum(len(f["removed"]) + len(f["added"]) for f in files)
        print(f"guard: PASS: {names}, {changed} changed line(s): allowed paths and file types, "
              "small enough, tests and safety settings untouched")
        if not args.check_only:
            note.write_text(text + "\n## Guard\n\n"
                            f"PASS: {names}, {changed} changed line(s), within the patch policy of guard.py. "
                            "The guard checks the patch's shape, not whether the fix is right: review it.\n",
                            encoding="utf-8")
        return 0

    for problem in found:
        print(f"guard: REJECTED: {problem}")
    if args.check_only:
        print(f"guard: {len(found)} problem(s): this patch would be dropped")
        return 1
    rejected = patch.with_name("rejected.patch")
    patch.replace(rejected)
    head = ["# Dropped by the guard: not for review", "",
            f"guard.py found {len(found)} problem(s) in the patch, now kept as rejected.patch for the record only:", ""]
    head += [f"- {problem}" for problem in found]
    head += ["", "Do not apply rejected.patch. The failing checks still point at the problem: fix the chart yourself.",
             "", ""]
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("\n".join(head) + text, encoding="utf-8")
    print(f"guard: dropped the patch: {rejected} is kept for the record, not for review")
    return 1


if __name__ == "__main__":
    sys.exit(main())
