"""Lab 16: check the citations in a RAG answer, in plain Python (no model, no network, no extra package).

The same file as 15-web-ui/citations.py (itself copied from 10-citations), copied so that this folder, and the image
built from it, holds everything the app needs. app.py uses is_refusal(), cited_numbers() and check_citations() on the
streamed answer once it is complete.

ask_with_sources.py in 10-citations numbers the retrieved chunks [1] to [4] and asks the model for JSON such as
    {"answer": "The notice period is one month for permanent staff [1].", "sources": [1]}
The functions below check that reply before anyone reads it:

    check_citations()  the hard rules: every cited number is one of the retrieved chunks, and an answer that is not
                       a refusal cites at least one chunk. A reply that breaks them is retried once, then rejected.
    support()          a soft check: the key words of a claim should appear in the chunks it cites.
    best_quote()       the sentence of a chunk that shares the most key words with the claims that cite it.

The key-word check is deliberately simple. It catches a claim that cites a chunk about something else, but it cannot
tell whether a claim is true. Run this file to see both cases on four fixed replies:
    docker compose exec app python citations.py
"""
import re

REFUSAL = "not found in the documents"   # the exact answer for "the documents do not say"
MIN_SUPPORT = 0.5                        # supported: at least half of a claim's key words are in its cited chunks

MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")                      # [2], or [1, 3]; [1][3] is two markers
CLAIM_BREAK = re.compile(r"(?<=[.!?])\s+(?=[^\s\[])|(?<=\])\s+(?=[A-Z])")  # after "." or "] " before a new sentence
LIST_MARK = re.compile(r"^(?:[-*]|\d+\.)\s+")                          # "- " or "1. " at the start of a line
WORD = re.compile(r"[a-z0-9]+")
# Common words of four or more letters that say nothing about the topic of a sentence.
STOP_WORDS = {
    "about", "also", "been", "being", "does", "each", "from", "have", "here", "into", "just", "many", "more",
    "most", "much", "must", "only", "other", "same", "some", "such", "than", "that", "their", "them", "then",
    "there", "these", "they", "this", "those", "very", "what", "when", "where", "which", "while", "will", "with",
    "would", "your",
}


def is_refusal(answer):
    """True if the model said the documents do not hold the answer."""
    return REFUSAL in answer.lower()


def cited_numbers(text):
    """Every chunk number cited in the text, in order: "a [2] b [1, 3]" gives [2, 1, 3]."""
    numbers = []
    for group in MARKER.findall(text):
        numbers.extend(int(number) for number in group.split(","))
    return numbers


def split_claims(answer):
    """The answer cut into claims, one per sentence, each keeping the markers that follow it."""
    return [part.strip() for part in CLAIM_BREAK.split(answer.strip()) if part.strip()]


def check_citations(answer, sources, count):
    """The hard rules. Returns a list of problems; an empty list means the citations check out."""
    if is_refusal(answer):
        return []                                   # a refusal needs no sources
    cited = cited_numbers(answer) + list(sources)
    problems = []
    if not cited:
        problems.append("the answer cites no chunk: put a number such as [1] after each claim")
    unknown = sorted({number for number in cited if not 1 <= number <= count})
    if unknown:
        listed = ", ".join(f"[{number}]" for number in unknown)
        problems.append(f"cites {listed}, but only chunks [1] to [{count}] exist")
    return problems


def key_words(text):
    """The words that carry the meaning: numbers, and words of 4+ letters not on the stop list, without a plural s."""
    words = set()
    for word in WORD.findall(text.lower()):
        if word.isdigit() or (len(word) >= 4 and word not in STOP_WORDS):
            if word.endswith("s") and not word.endswith("ss"):
                word = word[:-1]                    # "days" and "day" count as the same word
            words.add(word)
    return words


def support(claim, cited_texts):
    """(key words of the claim found in the cited chunks, all key words of the claim), as two sets."""
    wanted = key_words(MARKER.sub(" ", claim))      # drop the markers, or [1] would count as the number 1
    found = wanted & key_words(" ".join(cited_texts))
    return found, wanted


def is_supported(found, wanted):
    """At least MIN_SUPPORT of the claim's key words are in its sources (a claim with no key words passes)."""
    return not wanted or len(found) >= MIN_SUPPORT * len(wanted)


def sentences(text):
    """The sentences of a chunk, without its heading lines and list markers."""
    result = []
    for line in text.splitlines():
        line = LIST_MARK.sub("", line.strip())
        if line and not line.startswith("#"):
            result.extend(part.strip() for part in CLAIM_BREAK.split(line) if part.strip())
    return result


def best_quote(chunk_text, claims):
    """The sentence of the chunk that shares the most key words with the claims that cite it (the first on a tie)."""
    wanted = key_words(MARKER.sub(" ", " ".join(claims)))
    candidates = sentences(chunk_text) or [chunk_text.strip()]
    return max(candidates, key=lambda sentence: len(key_words(sentence) & wanted))


# ---- python citations.py: the checks on four fixed replies ---------------------------------------------------
NOTICE_CHUNK = (   # the "Notice period" chunk of data/handbook/06-leaving-the-company.md, as index.py cuts it
    "## Notice period\n\n"
    "If you decide to resign, tell your manager and email the people team. The notice period is one month for "
    "permanent staff, and 7 days during your first three months, the probation period. Your notice starts on the "
    "day after we receive your email."
)
EXAMPLES = [       # (a reply's answer, what a person who reads chunk [1] would say about it)
    ("The notice period is one month for permanent staff [1].", ""),
    ("The notice period is one month [5].", ""),
    ("Refunds are paid within 5 working days [1].", ""),
    ("Permanent staff have 7 days of notice [1].",
     "false. The chunk gives permanent staff one month; 7 days is for probation."),
]


def demo():
    """Check each example against a retrieved set of 4 chunks, of which only chunk [1] is needed here."""
    count, chunks = 4, {1: NOTICE_CHUNK}
    print(f'Chunk [1] of {count}: 06-leaving-the-company.md, "Notice period"')
    for number, (answer, note) in enumerate(EXAMPLES, start=1):
        print(f"\n{number}. {answer}")
        problems = check_citations(answer, cited_numbers(answer), count)
        if problems:
            print(f"   rejected: {'; '.join(problems)}")
            continue
        found, wanted = support(answer, [chunks[n] for n in cited_numbers(answer)])
        verdict = "supported" if is_supported(found, wanted) else "weak support"
        print(f"   numbers ok; key words found in the cited chunk: {len(found)} of {len(wanted)}: {verdict}")
        if note:
            print(f"   but: {note}")


if __name__ == "__main__":
    demo()
