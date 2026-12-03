"""Lab 11: the test set and the answer check, in plain Python (no model, no network, no extra package).

run_eval.py uses two things from here:

    load_testset()   reads testset.jsonl, JSON Lines: one JSON object per line, one test question per object
    missing_facts()  the keyword check: which expected facts an answer does not contain

A test question looks like this (on one line in the file):
    {"id": "q05", "question": "How many days of paid annual leave do full-time staff get?",
     "expected_facts": ["18 days|eighteen days"], "expected_source": "03-leave.md", "should_refuse": false}
A fact lists the wordings it accepts, separated by |. A question the handbook does not answer has
"expected_facts": [], "expected_source": null and "should_refuse": true.

The keyword check is fast, free and gives the same result every time, but it reads words, not meaning.
Run this file to see it pass and fail four fixed answers:
    python3 scoring.py
"""
import json
import re
import sys

from citations import MARKER

FIELDS = {"id": (str, "a string"), "question": (str, "a string"), "expected_facts": (list, "a list"),
          "should_refuse": (bool, "true or false")}


def check_case(case):
    """What is wrong with one test case, or None if nothing is."""
    if not isinstance(case, dict):
        return "each line must be one JSON object"
    for field, (kind, name) in FIELDS.items():
        if not isinstance(case.get(field), kind):
            return f'"{field}" must be {name}'
    if not all(isinstance(fact, str) and fact.strip() for fact in case["expected_facts"]):
        return '"expected_facts" must hold non-empty strings'
    source = case.get("expected_source")
    if case["should_refuse"]:
        if source is not None or case["expected_facts"]:
            return 'a question to refuse has "expected_source": null and "expected_facts": []'
    elif not isinstance(source, str) or not case["expected_facts"]:
        return 'a question to answer needs an "expected_source" file name and at least one expected fact'
    return None


def load_testset(path):
    """The test cases of a JSONL file, as a list of dicts. Exits with the line number of a bad line."""
    if not path.is_file():
        sys.exit(f"Error: {path} not found")
    cases, seen = [], set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue                                    # blank lines are skipped
        try:
            case = json.loads(line)
        except ValueError as error:
            sys.exit(f"Error: {path} line {number} is not valid JSON: {error}")
        problem = check_case(case) or (f'the id "{case["id"]}" is used twice' if case["id"] in seen else None)
        if problem:
            sys.exit(f"Error: {path} line {number}: {problem}")
        seen.add(case["id"])
        cases.append(case)
    if not cases:
        sys.exit(f"Error: {path} holds no test cases")
    return cases


def normalise(text):
    """Lower case, hyphens as spaces, no thousands commas, single spaces: "2,000 Rupees" -> "2000 rupees"."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("-", " "))
    return " ".join(text.split())


def has_wording(text, wording):
    """True if the normalised text holds the wording from the start of a word; "5" is not found in "15" or "50"."""
    end = r"(?!\d)" if wording[-1].isdigit() else ""
    return re.search(r"(?<![a-z0-9])" + re.escape(wording) + end, text) is not None


def missing_facts(answer, facts):
    """The expected facts the answer lacks, as written in the test set. An empty list means the check passed."""
    text = normalise(MARKER.sub(" ", answer))           # drop the [1] markers first
    return [fact for fact in facts
            if not any(has_wording(text, normalise(w)) for w in fact.split("|") if w.strip())]


# ---- python3 scoring.py: the keyword check on four fixed answers --------------------------------------------
EXAMPLES = [   # (an answer, its expected facts, what a person who knows the handbook would say)
    ("Full-time staff get 18 days of paid annual leave [1].", ["18 days|eighteen days"], "right"),
    ("Overtime is paid at time and a half [2].", ["one and a half|1.5"], "right, in a wording not listed"),
    ("You can carry 15 days into the next year [1].", ["5|five", "march"], "wrong: 5 days, used by March"),
    ("It is not 18 days of annual leave [1].", ["18 days|eighteen days"], "wrong, yet the keywords are there"),
]


def demo():
    for number, (answer, facts, person) in enumerate(EXAMPLES, start=1):
        missing = missing_facts(answer, facts)
        verdict = "pass" if not missing else "fail, missing " + ", ".join(fact.split("|")[0] for fact in missing)
        print(f"{number}. {answer}\n   keyword check: {verdict}   a person: {person}")


if __name__ == "__main__":
    demo()
