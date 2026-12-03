"""Lab 11: an optional second opinion. A local model grades one answer against the expected facts, with a rubric.

run_eval.py --judge calls judge() for every question the app answered. The keyword check in run_eval.py looks for
exact wordings, so it fails "time and a half" when the test set only lists "1.5". A judge reads meaning instead, but
it is another model call, so it is slower, and it can be wrong too. Use it as a second opinion: read the answers
where the judge and the keyword check disagree, and decide yourself.

The judge is the same small model as the app by default. A different model (for example qwen2.5:3b from
06-agent-loop, with --judge-model qwen2.5:3b) is less likely to share the app's blind spots.
"""
import json

from rag import CHAT_MODEL, chat

RUBRIC = (
    "You grade one answer of a staff handbook assistant against the expected facts. "
    "Grade pass if the answer states every expected fact, in any wording, and says nothing that contradicts them. "
    "Grade fail if an expected fact is missing or wrong. "
    "Ignore style, length and markers such as [1]. "
    'Reply with one JSON object: {"reason": "one short sentence", "verdict": "pass" or "fail"}.'
)
SCHEMA = {   # sent in "format", as in 04-structured-json: the reason first, so the verdict follows from it
    "type": "object",
    "properties": {"reason": {"type": "string"}, "verdict": {"type": "string", "enum": ["pass", "fail"]}},
    "required": ["reason", "verdict"],
}


def judge(question, facts, answer, model):
    """("pass", "fail" or "error", a one-sentence reason). A fact's wordings, "18 days|eighteen days", read as "or"."""
    expected = "; ".join(" or ".join(w.strip() for w in fact.split("|") if w.strip()) for fact in facts)
    messages = [
        {"role": "system", "content": RUBRIC},
        {"role": "user", "content": f"Question: {question}\nExpected facts: {expected}\nAnswer to grade: {answer}"},
    ]
    reply = chat(messages, model, fmt=SCHEMA)[0]
    try:
        data = json.loads(reply)
        verdict, reason = data["verdict"], str(data["reason"])
    except (ValueError, KeyError, TypeError):
        return "error", f"the judge did not reply with the JSON asked for: {reply[:80]}"
    if verdict not in ("pass", "fail"):
        return "error", f"the judge's verdict {verdict!r} is not pass or fail"
    return verdict, reason


if __name__ == "__main__":
    # A quick look without the app: an answer that a keyword check listing only "one and a half|1.5" would fail.
    # The verdict should be pass; the reason's wording varies.
    print(judge("How is overtime paid?", ["one and a half|1.5"],
                "Overtime is paid at time and a half, or you can take the time off later [1].", CHAT_MODEL))
