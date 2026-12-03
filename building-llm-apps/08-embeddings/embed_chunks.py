"""Lab 08: embed every chunk of the handbook and save the vectors to embeddings.json.

Cuts the handbook from 07-chunking with that lab's own chunk.py, in the settings of the previous lesson
(--mode headings --size 800, 34 chunks), sends the chunk texts to Ollama's /api/embed endpoint 32 at a time,
and writes one vector per chunk to a JSON file, next to the chunk's id, text and metadata.

Run in this folder (with the Ollama container from 01-ollama-setup running and nomic-embed-text pulled):
    python3 embed_chunks.py
    python3 embed_chunks.py --batch-size 8          # more, smaller requests (5 instead of 2)
    python3 embed_chunks.py --folder my-docs        # any folder of .md files

embeddings.json looks like this (each "embedding" holds 768 numbers for nomic-embed-text):
    {"model": "nomic-embed-text", "document_prefix": "search_document: ", "query_prefix": "search_query: ",
     "dimensions": 768,
     "chunks": [{"id": "01-welcome.md#0", "source": "01-welcome.md", "section": "Welcome to Kettle and Leaf",
                 "start": 0, "length": 315, "text": "# Welcome to Kettle and Leaf ...", "embedding": [...]}, ...]}
The id is the source file and the start offset of the chunk. The model name and the task labels are saved too,
so the code that searches this file later can check that it embeds questions with the same model.
"""
import argparse
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

from embed_demo import DEFAULT_MODEL, DOCUMENT_PREFIX, QUERY_PREFIX, EmbedError, embed

CHUNK_PY = Path(__file__).resolve().parent.parent / "07-chunking" / "chunk.py"
MODE, SIZE, OVERLAP = "headings", 800, 100      # the settings of the previous lesson


def load_chunker():
    """Import 07-chunking/chunk.py, so these are exactly the chunks of the previous lesson."""
    if not CHUNK_PY.is_file():
        sys.exit(f"Error: {CHUNK_PY} not found. Keep 08-embeddings next to 07-chunking, as in course-labs.")
    spec = importlib.util.spec_from_file_location("chunker", CHUNK_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def batches(items, size):
    """The items in lists of at most size, in order."""
    for start in range(0, len(items), size):
        yield items[start:start + size]


def main() -> int:
    parser = argparse.ArgumentParser(description="Embed every chunk of a folder of .md files and save the vectors.")
    parser.add_argument("--folder", type=Path, default=Path("../07-chunking/data/handbook"),
                        help="the .md files to chunk and embed (default: ../07-chunking/data/handbook)")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="an embedding model you have pulled")
    parser.add_argument("--batch-size", type=int, default=32, help="chunks per request (default: 32)")
    parser.add_argument("--out", type=Path, default=Path("embeddings.json"),
                        help="where to save the vectors (default: embeddings.json)")
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    if not args.folder.is_dir():
        parser.error(f"{args.folder} is not a folder; run this in 08-embeddings")
    files = sorted(args.folder.glob("*.md"))
    if not files:
        parser.error(f"no .md files in {args.folder}")

    # 1. Read the chunks: the same code and settings as `chunk.py --mode headings --size 800`.
    chunker = load_chunker()
    chunks = []
    for path in files:
        chunks.extend(chunker.chunk_text(path.name, path.read_text(encoding="utf-8"), MODE, SIZE, OVERLAP))
    if not chunks:
        parser.error(f"the .md files in {args.folder} hold no text to embed")
    print(f"Read {len(chunks)} chunks from {len(files)} files in {args.folder} "
          f"(chunk.py --mode {MODE} --size {SIZE})")

    # 2. Embed them a batch at a time, and 3. collect the vectors in the same order as the chunks.
    total = math.ceil(len(chunks) / args.batch_size)
    print(f"Embedding with {args.model}, {args.batch_size} chunks per request:")
    vectors, started = [], time.monotonic()
    for number, batch in enumerate(batches(chunks, args.batch_size), start=1):
        texts = [DOCUMENT_PREFIX + chunk["text"] for chunk in batch]
        try:
            vectors.extend(embed(texts, args.model))
        except EmbedError as error:
            print(f"Error: {error}")
            return 1
        print(f"  batch {number}/{total}: chunks {len(vectors) - len(batch) + 1}-{len(vectors)} "
              f"-> {len(batch)} vectors")
    seconds = time.monotonic() - started

    lengths = {len(vector) for vector in vectors}
    if len(lengths) != 1:
        print(f"Error: the vectors have different lengths {sorted(lengths)}; nothing was saved.")
        return 1
    dimensions = lengths.pop()

    # 4. Save each vector next to its chunk id, so a search can say which chunk it found.
    records = [{"id": f"{chunk['source']}#{chunk['start']}", **chunk, "embedding": vector}
               for chunk, vector in zip(chunks, vectors)]
    index = {"model": args.model, "document_prefix": DOCUMENT_PREFIX, "query_prefix": QUERY_PREFIX,
             "dimensions": dimensions, "chunks": records}
    with args.out.open("w", encoding="utf-8") as out:
        json.dump(index, out, ensure_ascii=False)
    print(f"Done in {seconds:.1f} s: {len(records)} vectors of {dimensions} numbers")
    print(f"Saved to {args.out} (model: {args.model}, first id: {records[0]['id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
