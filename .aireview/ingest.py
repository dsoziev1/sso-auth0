#!/usr/bin/env python3
"""Build the RAG index over the target repo's DOCS + CODE.

Docs (README, docs/*.md, schemas/*) are cleaned and sentence-chunked (day31);
source code (*.py/*.js/*.sh …) is kept verbatim and split by the fixed-size code
chunker (codechunk.py). Both chunk lists are embedded together (fastembed
bge-small, offline, cached) and saved to one local numpy index (INDEX_DIR).

Used by review.py to fetch project context (conventions, policies, related code)
for the diff under review.
"""

from __future__ import annotations

from pathlib import Path

from chunking import build_chunks
from codechunk import chunk_code
from config import (CODE_GLOBS, CORPUS_TITLE, DEFAULT_EMBEDDER, DOC_GLOBS,
                    INDEX_DIR, TARGET_PROJECT)
from embeddings import Embedder
from index_io import save_index_to
from md_extract import clean_markdown

_CODE_SUFFIXES = {".py", ".js", ".ts", ".sh", ".go", ".rb", ".java"}


def _collect(globs: list[str]) -> list[Path]:
    files: list[Path] = []
    for pattern in globs:
        files.extend(sorted(TARGET_PROJECT.glob(pattern)))
    seen, out = set(), []
    for f in files:
        if f.is_file() and f not in seen:
            seen.add(f)
            out.append(f)
    return out


def _doc_page(path: Path) -> dict | None:
    rel = path.relative_to(TARGET_PROJECT).as_posix()
    raw = path.read_text(encoding="utf-8", errors="ignore")
    if not raw.strip():
        return None
    if path.suffix.lower() == ".md":
        ex = clean_markdown(raw, url=rel, keep_code=True)
        return {"url": rel, "title": ex.title or rel,
                "section": ex.section or path.parent.name, "text": ex.text.strip()}
    return {"url": rel, "title": rel, "section": path.parent.name, "text": raw.strip()}


def reindex() -> dict:
    """Rebuild the docs+code index. Returns a summary."""
    # docs → sentence chunks
    doc_files = _collect(DOC_GLOBS)
    pages = [p for p in (_doc_page(f) for f in doc_files) if p and p["text"]]
    doc_chunks = build_chunks(pages, source=CORPUS_TITLE, id_prefix="doc")

    # code → fixed-size line-window chunks
    code_files = [f for f in _collect(CODE_GLOBS)
                  if f.suffix.lower() in _CODE_SUFFIXES]
    code_chunks = []
    seq = 0
    for f in code_files:
        rel = f.relative_to(TARGET_PROJECT).as_posix()
        raw = f.read_text(encoding="utf-8", errors="ignore")
        if not raw.strip():
            continue
        chunks, seq = chunk_code(raw, rel, "code", seq, CORPUS_TITLE)
        code_chunks.extend(chunks)

    all_chunks = doc_chunks + code_chunks
    if not all_chunks:
        raise SystemExit(f"No docs/code found under {TARGET_PROJECT}.")

    embedder = Embedder(DEFAULT_EMBEDDER)
    vectors = embedder.embed([c.text for c in all_chunks])
    manifest = {
        "embedder": DEFAULT_EMBEDDER, "corpus": CORPUS_TITLE,
        "target": str(TARGET_PROJECT),
        "n_doc_files": len(pages), "n_code_files": len(code_files),
        "n_doc_chunks": len(doc_chunks), "n_code_chunks": len(code_chunks),
        "n_chunks": len(all_chunks),
    }
    save_index_to(INDEX_DIR, all_chunks, vectors, manifest, use_faiss=False)
    return {"doc_files": len(pages), "code_files": len(code_files),
            "doc_chunks": len(doc_chunks), "code_chunks": len(code_chunks),
            "chunks": len(all_chunks), "dir": str(INDEX_DIR)}


if __name__ == "__main__":
    s = reindex()
    print(f"Indexed {s['doc_files']} docs ({s['doc_chunks']} chunks) + "
          f"{s['code_files']} code files ({s['code_chunks']} chunks) "
          f"= {s['chunks']} chunks")
    print(f"Index: {s['dir']}")
