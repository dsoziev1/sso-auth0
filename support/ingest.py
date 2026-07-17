#!/usr/bin/env python3
"""Build the support knowledge-base index: FAQ + product docs.

Corpus = data/faq.md (support Q&A) + the sso-auth0 README and docs/*.md. Markdown
is cleaned and sentence-chunked, embedded locally with fastembed (offline, cached),
and saved to a local numpy index (INDEX_DIR). support.py retrieves from it.
"""

from __future__ import annotations

from pathlib import Path

from .chunking import build_chunks
from .config import (CORPUS_TITLE, DEFAULT_EMBEDDER, DOC_GLOBS, FAQ_PATH,
                    INDEX_DIR, PRODUCT_PROJECT)
from .embeddings import Embedder
from .index_io import save_index_to
from .md_extract import clean_markdown


def _md_page(path: Path, url: str) -> dict | None:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    if not raw.strip():
        return None
    ex = clean_markdown(raw, url=url, keep_code=True)
    return {"url": url, "title": ex.title or url,
            "section": ex.section or path.parent.name, "text": ex.text.strip()}


def _collect() -> list[dict]:
    pages: list[dict] = []
    if FAQ_PATH.is_file():
        p = _md_page(FAQ_PATH, "faq.md")
        if p:
            pages.append(p)
    for pattern in DOC_GLOBS:
        for f in sorted(PRODUCT_PROJECT.glob(pattern)):
            if f.is_file():
                p = _md_page(f, f.relative_to(PRODUCT_PROJECT).as_posix())
                if p and p["text"]:
                    pages.append(p)
    return pages


def reindex() -> dict:
    pages = _collect()
    if not pages:
        raise SystemExit("No KB found (faq.md + product docs).")
    chunks = build_chunks(pages, source=CORPUS_TITLE, id_prefix="kb")
    embedder = Embedder(DEFAULT_EMBEDDER)
    vectors = embedder.embed([c.text for c in chunks])
    manifest = {"embedder": DEFAULT_EMBEDDER, "corpus": CORPUS_TITLE,
                "n_pages": len(pages), "n_chunks": len(chunks),
                "pages": [p["url"] for p in pages]}
    save_index_to(INDEX_DIR, chunks, vectors, manifest, use_faiss=False)
    return {"pages": len(pages), "chunks": len(chunks), "dir": str(INDEX_DIR),
            "sources": [p["url"] for p in pages]}


if __name__ == "__main__":
    s = reindex()
    print(f"Indexed {s['pages']} pages → {s['chunks']} chunks")
    for src in s["sources"]:
        print(f"  • {src}")
