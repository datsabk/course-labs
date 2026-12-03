"""Lab 16, the index step: the same script as 15-web-ui/index.py, except that it saves to INDEX_PATH when that is set.

Run it once after the models are pulled, and again whenever the documents, the chunk settings or the embedding model
change. In this lab it runs inside the app container, where docker-compose.yml sets INDEX_PATH=/data/index.json and
/data is the named volume index-data, so the index outlives the container:
    docker compose exec app python index.py
app.py reads the file when the first question arrives and keeps it in memory, so after a rebuild of the index run
    docker compose restart app

data/handbook holds the same six handbook files as lessons 7 to 15. The default settings (headings, 800, 100) give
the same 34 chunks as before. Each chunk keeps its source file and section, which the web page shows as its
Sources list. index.json looks like this:
    {"model": "nomic-embed-text", "document_prefix": "search_document: ", "query_prefix": "search_query: ",
     "dimensions": 768, "chunking": {"mode": "headings", "size": 800, "overlap": 100},
     "chunks": [{"id": "01-welcome.md#0", "source": "01-welcome.md", "section": "Welcome to Kettle and Leaf",
                 "start": 0, "length": 315, "text": "# Welcome to Kettle and Leaf ...", "embedding": [...]}, ...]}
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from rag import DOCUMENT_PREFIX, EMBED_MODEL, QUERY_PREFIX, OllamaError, embed

BATCH_SIZE = 32                                  # chunks per /api/embed request, as in lesson 8
SUFFIXES = {".md", ".txt"}                       # the files this script reads, as plain UTF-8 text
DEFAULT_OUT = Path(os.environ.get("INDEX_PATH", "index.json"))   # docker-compose.yml: /data/index.json

# ---- chunking: the same code as 07-chunking/chunk.py ------------------------------------------------------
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
    """(start, end, heading) for each Markdown section. A heading with no text of its own joins the next one."""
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


# ---- the index step ---------------------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Chunk and embed a folder of .md or .txt files into one index file.")
    parser.add_argument("folder", type=Path, nargs="?", default=Path("data/handbook"),
                        help="a folder of .md or .txt files (default: data/handbook)")
    parser.add_argument("--mode", choices=["fixed", "headings"], default="headings",
                        help="headings: sections, then paragraphs, then size (default); fixed: windows of --size")
    parser.add_argument("--size", type=int, default=800, help="the longest chunk, in characters (default: 800)")
    parser.add_argument("--overlap", type=int, default=100,
                        help="characters that neighbouring windows share (default: 100)")
    parser.add_argument("--model", default=EMBED_MODEL, help="an embedding model you have pulled")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help=f"where to save the index (default: $INDEX_PATH or index.json, here {DEFAULT_OUT})")
    args = parser.parse_args()
    if args.size < 1:
        parser.error("--size must be at least 1")
    if not 0 <= args.overlap < args.size:
        parser.error("--overlap must be 0 or more and smaller than --size")
    if not args.folder.is_dir():
        parser.error(f"{args.folder} is not a folder; run this in 16-capstone or in its app container")
    files = sorted(p for p in args.folder.iterdir() if p.is_file() and p.suffix in SUFFIXES)
    if not files:
        parser.error(f"no .md or .txt files in {args.folder}")

    # 1. Load each file as one string, and 2. cut it into chunks that remember where they came from.
    chunks = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            parser.error(f"{path} is not UTF-8 text")
        chunks.extend(chunk_text(path.name, text, args.mode, args.size, args.overlap))
    if not chunks:
        parser.error(f"the files in {args.folder} hold no text to index")
    print(f"Loaded {len(files)} files from {args.folder} and cut {len(chunks)} chunks "
          f"(--mode {args.mode} --size {args.size} --overlap {args.overlap})")

    # 3. Embed the chunks 32 at a time. The vectors come back in order: vector i belongs to chunk i.
    vectors, started = [], time.monotonic()
    for first in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[first:first + BATCH_SIZE]
        try:
            vectors.extend(embed([DOCUMENT_PREFIX + chunk["text"] for chunk in batch], args.model))
        except OllamaError as error:
            print(f"Error: {error}")
            return 1
    lengths = {len(vector) for vector in vectors}
    if len(lengths) != 1:
        print(f"Error: the vectors have different lengths {sorted(lengths)}; nothing was saved.")
        return 1
    dimensions = lengths.pop()
    print(f"Embedded {len(vectors)} chunks with {args.model} in {time.monotonic() - started:.1f} s, "
          f"{dimensions} numbers each")

    # 4. Store the chunks, their vectors and the settings in one JSON file: no vector database needed.
    index = {
        "model": args.model, "document_prefix": DOCUMENT_PREFIX, "query_prefix": QUERY_PREFIX,
        "dimensions": dimensions,
        "chunking": {"mode": args.mode, "size": args.size, "overlap": args.overlap},
        "chunks": [{"id": f"{chunk['source']}#{chunk['start']}", **chunk, "embedding": vector}
                   for chunk, vector in zip(chunks, vectors)],
    }
    try:
        with args.out.open("w", encoding="utf-8") as out:
            json.dump(index, out, ensure_ascii=False)
    except OSError as error:                      # for example a folder the app user may not write to
        print(f"Error: cannot write {args.out}: {error.strerror}")
        return 1
    print(f"Saved the chunks and their vectors to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
