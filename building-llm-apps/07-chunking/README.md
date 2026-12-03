# 07-chunking: chunking documents for RAG

Lesson: [Chunking Documents for RAG: A Practical Guide](https://abhishekkothari.in/courses/building-llm-apps/chunking-documents-for-rag.html)

`chunk.py` splits the Markdown files of a small, made-up staff handbook into **chunks**: pieces small enough for a
search to return just the relevant part, and large enough to make sense on their own. It prints how many chunks each
file gave and the first few chunks in full, each with its source file, its start offset (the position of its first
character in the file, counting from 0) and its length in characters.

| File | What it is |
| --- | --- |
| `chunk.py` | The chunker: `--mode fixed` (windows of `--size` characters with `--overlap`) or `--mode headings` (sections, then paragraphs, then size) |
| `data/handbook/` | Six Markdown files of the staff handbook of Kettle and Leaf, the fictional tea shop from `06-agent-loop`: `01-welcome.md`, `02-working-hours.md`, `03-leave.md`, `04-pay-and-expenses.md`, `05-customer-returns.md`, `06-leaving-the-company.md` |

**Port:** none. This lab only reads files: it calls no model, starts no server and opens no port, so Ollama does not
need to be running. The later RAG labs reuse this handbook and the chunking code.

**You need:** Python 3.10 or newer. `chunk.py` uses only the standard library, so there is no `requirements.txt` and
nothing to install; any activated virtual environment from an earlier lab works too.

## Start it

In this folder:

```sh
python3 chunk.py data/handbook --size 800 --overlap 100
```

You should see this (the chunk texts are trimmed here; the script prints them in full):

```text
Read 6 files from data/handbook (8,132 characters)
Mode: fixed | size: 800 | overlap: 100

Chunks per file:
    2  01-welcome.md
    2  02-working-hours.md
    3  03-leave.md
    2  04-pay-and-expenses.md
    2  05-customer-returns.md
    2  06-leaving-the-company.md
   13  total

First 3 chunks:

--- chunk 1 | 01-welcome.md | start 0 | length 800 ---
# Welcome to Kettle and Leaf
...
- Care for each other: we speak kindly, share what we know and ask for help early.

## Your first

--- chunk 2 | 01-welcome.md | start 700 | length 752 ---
t.
- Care for each other: we speak kindly, share what we know and ask for help early.

## Your first week
...

--- chunk 3 | 02-working-hours.md | start 0 | length 800 ---
# Working hours
...
```

How to tell it worked: the counts add up to the total, chunk 2 starts at 700 (800 minus the 100 overlap), and its
first 100 characters are the last 100 of chunk 1. Chunk 1 ends inside the heading `## Your first week`; chunk 2
holds that heading whole, which is what the overlap is for. The last chunk of a file is shorter (752 here), and no
chunk spans two files. The output is the same on every run: no model is involved.

## Check it: other sizes, headings mode and saving the chunks

```sh
python3 chunk.py data/handbook --size 400 --overlap 100
python3 chunk.py data/handbook --size 1600 --overlap 100
python3 chunk.py data/handbook --mode headings --size 800
python3 chunk.py data/handbook --mode headings --out chunks.jsonl --show 0
```

You should see:

- `--size 400`: `28  total`, more and smaller chunks. `--size 1600`: `7  total`, because every file except
  `03-leave.md` (1,742 characters) now fits in one chunk.
- `--mode headings`: `34  total`, one chunk per section, and each header line includes the section, for example
  `--- chunk 1 | 01-welcome.md | start 0 | length 315 | section: Welcome to Kettle and Leaf ---`. In
  `03-leave.md` the "Annual leave" section is 939 characters, longer than 800, so it is cut at a blank line into two
  chunks of 655 and 282 characters. Both keep `section: Annual leave`.
- `--out chunks.jsonl`: `Saved 34 chunks to chunks.jsonl`. Each line of the file is one JSON object with
  `source`, `section`, `start`, `length` and `text`; `head -n 1 chunks.jsonl` shows the first.

Try your own documents too: point `chunk.py` at any folder of `.md` files.

## Stop it

The script exits by itself, and nothing keeps running. Delete `chunks.jsonl` if you made one and no longer need it.

## Common errors

- **`chunk.py: error: --overlap must be 0 or more and smaller than --size`:** with `--size 100` you also need a
  smaller overlap, for example `--overlap 20`.
- **`chunk.py: error: data/handbook is not a folder`:** run the command in `07-chunking`, where `data/handbook/` is.
- **`chunk.py: error: no .md files in ...`:** the folder exists but holds no `.md` files; the script does not look
  in subfolders.
- **`chunk.py: error: ... is not UTF-8 text`:** save the file as UTF-8, or leave it out of the folder.
- **`SyntaxError` or `python3: command not found`:** check `python3 --version` shows 3.10 or newer.
