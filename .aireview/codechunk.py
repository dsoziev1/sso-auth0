#!/usr/bin/env python3
"""Fixed-size code chunker for the RAG index.

The day31 sentence chunker is wrong for source code (no sentence punctuation → it
hard-splits mid-line and mangles functions). This chunker splits code into
line-windows (~CODE_CHUNK_LINES lines, with overlap), preferring to start a window
at a top-level `def`/`class` or a blank line so chunks align with logical units.
Emits the same `Chunk` dataclass so everything downstream is unchanged.
"""

from __future__ import annotations

import re

from chunking import Chunk
from config import CODE_CHUNK_LINES, CODE_CHUNK_OVERLAP

_BOUNDARY = re.compile(r"^(def |class |async def |function |export |const |# ---|// ---)")


def _snap_start(lines: list[str], i: int, lookback: int = 6) -> int:
    """Move the window start up to a nearby def/class/blank boundary."""
    for j in range(i, max(0, i - lookback) - 1, -1):
        if j == 0 or not lines[j - 1].strip() or _BOUNDARY.match(lines[j]):
            return j
    return i


def chunk_code(text: str, path: str, id_prefix: str, start_seq: int,
               source: str) -> tuple[list[Chunk], int]:
    """Split one code file into overlapping line-window Chunks."""
    lines = text.splitlines()
    n = len(lines)
    out: list[Chunk] = []
    seq = start_seq
    i = 0
    step = max(1, CODE_CHUNK_LINES - CODE_CHUNK_OVERLAP)
    while i < n:
        start = _snap_start(lines, i)
        end = min(n, start + CODE_CHUNK_LINES)
        body = "\n".join(lines[start:end]).strip("\n")
        if body.strip():
            # prefix with a locator so the model & citations know the file+lines
            header = f"# file: {path}  lines {start + 1}-{end}"
            chunk_text = f"{header}\n{body}"
            out.append(Chunk(
                chunk_id=f"{id_prefix}__{seq:06d}",
                source=source,
                url=path,
                title=path,
                section=f"code:{path}",
                char_count=len(chunk_text),
                text=chunk_text,
            ))
            seq += 1
        if end >= n:
            break
        i = start + step
    return out, seq
