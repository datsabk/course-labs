"""Split the Markdown files in a folder into chunks for RAG, and show what you got.

Lab 07 of the free course Building LLM Apps:
https://abhishekkothari.in/courses/building-llm-apps/chunking-documents-for-rag.html

    python3 chunk.py data/handbook --size 800 --overlap 100
    python3 chunk.py data/handbook --mode headings
    python3 chunk.py data/handbook --mode headings --out chunks.jsonl

Two ways to cut, both measured in characters:

  fixed     windows of --size characters; each window starts --size minus --overlap characters after the
            one before, so neighbours share --overlap characters. The last window of a file is shorter.
  headings  one chunk per Markdown section (a heading and the text under it). A section longer than --size
            is cut at blank lines into groups of whole paragraphs, and a single paragraph longer than
            --size is cut into fixed windows with overlap.

Every chunk keeps its metadata: the source file, the section heading (headings mode only), the start offset
(the position of its first character in the file, counting from 0) and its length in characters.
Only the Python standard library is used, so there is nothing to install.
"""
import argparse
import json
import re
from pathlib import Path

HEADING = re.compile(r"^#{1,6} ", re.MULTILINE)  # the start of a heading line, such as "## Sick leave"
PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n\s*")   # one or more blank lines between paragraphs


def windows(start, end, size, overlap):
    """Fixed-size windows over text[start:end], as (start, end) pairs."""
    step = size - overlap
    while start < end:
        stop = min(start + size, end)
        yield start, stop
        if stop == end:
            break
        start += step


def sections(text):
    """(start, end, heading) for each Markdown section. A heading with no text of its own joins the next one.

    Lines inside code blocks that start with "# " also count as headings; the handbook has no code blocks.
    """
    cuts = [match.start() for match in HEADING.finditer(text)]
    if not cuts or cuts[0] > 0:
        cuts.insert(0, 0)                         # text before the first heading is a section too
    cuts.append(len(text))
    start = 0
    for here, after in zip(cuts, cuts[1:]):
        first_line, _, body = text[here:after].partition("\n")
        if not body.strip() and after < len(text):
            continue                              # only a heading: keep it with the next section
        heading = first_line.lstrip("#").strip() if HEADING.match(first_line) else ""
        yield start, after, heading
        start = after


def trim(text, start, end):
    """Move start and end inwards past spaces and newlines."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def split_section(text, start, end, size, overlap):
    """One section as (start, end) pairs: whole if it fits, else whole paragraphs, else fixed windows."""
    start, end = trim(text, start, end)
    if end - start <= size:
        return [(start, end)] if end > start else []
    paragraphs, pos = [], start
    for gap in PARAGRAPH_BREAK.finditer(text, start, end):
        paragraphs.append((pos, gap.start()))
        pos = gap.end()
    paragraphs.append((pos, end))
    pieces, piece = [], None                      # piece: the (start, end) being filled with paragraphs
    for p_start, p_end in paragraphs:
        if piece and p_end - piece[0] <= size:
            piece = (piece[0], p_end)             # this paragraph still fits: add it
            continue
        if piece:
            pieces.append(piece)
            piece = None
        if p_end - p_start <= size:
            piece = (p_start, p_end)
        else:                                     # one paragraph longer than size: cut it by size
            pieces.extend(windows(p_start, p_end, size, overlap))
    if piece:
        pieces.append(piece)
    return pieces


def chunk_text(name, text, mode, size, overlap):
    """The chunks of one file's text, each a dict with its metadata and its text."""
    if mode == "fixed":
        spans = [(s, e, "") for s, e in windows(0, len(text), size, overlap)]
    else:
        spans = [(s, e, heading)
                 for sec_start, sec_end, heading in sections(text)
                 for s, e in split_section(text, sec_start, sec_end, size, overlap)]
    return [{"source": name, "section": heading, "start": s, "length": e - s, "text": text[s:e]}
            for s, e, heading in spans]


def main():
    parser = argparse.ArgumentParser(description="Split the .md files in a folder into chunks and show them.")
    parser.add_argument("folder", type=Path, help="a folder of .md files, for example data/handbook")
    parser.add_argument("--mode", choices=["fixed", "headings"], default="fixed",
                        help="fixed: windows of --size characters; headings: sections, then paragraphs, "
                             "then size (default: fixed)")
    parser.add_argument("--size", type=int, default=800, help="the longest chunk, in characters (default: 800)")
    parser.add_argument("--overlap", type=int, default=100,
                        help="characters that neighbouring windows share (default: 100)")
    parser.add_argument("--show", type=int, default=3, help="how many chunks to print in full (default: 3)")
    parser.add_argument("--out", type=Path, help="also save every chunk to this file, one JSON object per line")
    args = parser.parse_args()
    if args.size < 1:
        parser.error("--size must be at least 1")
    if not 0 <= args.overlap < args.size:
        parser.error("--overlap must be 0 or more and smaller than --size")
    if not args.folder.is_dir():
        parser.error(f"{args.folder} is not a folder")
    files = sorted(args.folder.glob("*.md"))
    if not files:
        parser.error(f"no .md files in {args.folder}")

    chunks, counts, characters = [], [], 0
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            parser.error(f"{path} is not UTF-8 text")
        characters += len(text)
        file_chunks = chunk_text(path.name, text, args.mode, args.size, args.overlap)
        chunks.extend(file_chunks)
        counts.append((path.name, len(file_chunks)))

    print(f"Read {len(files)} files from {args.folder} ({characters:,} characters)")
    print(f"Mode: {args.mode} | size: {args.size} | overlap: {args.overlap}")
    print("\nChunks per file:")
    for name, count in counts:
        print(f"  {count:>3}  {name}")
    print(f"  {len(chunks):>3}  total")

    shown = chunks[:max(args.show, 0)]
    if shown:
        print(f"\nFirst {len(shown)} chunks:")
    for number, chunk in enumerate(shown, start=1):
        section = f" | section: {chunk['section']}" if chunk["section"] else ""
        print(f"\n--- chunk {number} | {chunk['source']} | start {chunk['start']} "
              f"| length {chunk['length']}{section} ---")
        print(chunk["text"])

    if args.out:
        with args.out.open("w", encoding="utf-8") as out:
            for chunk in chunks:
                out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
        print(f"\nSaved {len(chunks)} chunks to {args.out}")


if __name__ == "__main__":
    main()
