#!/usr/bin/env python3
"""Configuration for Day 32 — automated AI code review.

The reviewer works over a target repo (default /home/denis/sso-auth0), builds a
RAG index over its DOCS + CODE, gets a PR diff, and asks DeepSeek to produce a
structured review (bugs / architecture / recommendations). LLM is cloud DeepSeek
(default deepseek-reasoner); retrieval is local fastembed (offline). Secrets come
from .env / CI secrets, never source.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

HERE = Path(__file__).resolve().parent

# --- target repo ------------------------------------------------------------
TARGET_PROJECT = Path(os.getenv("TARGET_PROJECT", "/home/denis/sso-auth0")).resolve()

# corpus = docs + code of the target
DOC_GLOBS = ["README.md", "docs/*.md", "schemas/*.json", "schemas/*.yaml",
             "schemas/*.yml"]
CODE_GLOBS = ["*.py", "samples/**/*.py", "samples/**/*.js", "*.js",
              "*.sh", "run.sh"]

# --- local RAG index (gitignored; rebuilt by ingest) ------------------------
INDEX_DIR = HERE / "index" / "project"
CACHE_DIR = HERE / "cache"
CACHE_DIR.mkdir(exist_ok=True)
CORPUS_TITLE = "project documentation + source code"

# --- chunking ---------------------------------------------------------------
# docs (sentence-based, from day31)
CHUNK_TARGET = int(os.getenv("CHUNK_TARGET", "260"))
CHUNK_MIN = int(os.getenv("CHUNK_MIN", "180"))
CHUNK_MAX = int(os.getenv("CHUNK_MAX", "340"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "70"))
# code (fixed-size, this project)
CODE_CHUNK_LINES = int(os.getenv("CODE_CHUNK_LINES", "48"))
CODE_CHUNK_OVERLAP = int(os.getenv("CODE_CHUNK_OVERLAP", "10"))

# --- embeddings (fastembed, local, offline) ---------------------------------
EMBEDDERS = {"fastembed": ("fastembed", "BAAI/bge-small-en-v1.5", 384)}
DEFAULT_EMBEDDER = "fastembed"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# --- retrieval + rerank -----------------------------------------------------
RETRIEVE_K_BEFORE = int(os.getenv("RETRIEVE_K_BEFORE", "30"))
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "1") != "0"
RERANK_STAGE1_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
RERANK_STAGE2_MODEL = "Xenova/ms-marco-MiniLM-L-12-v2"
CROSS_ENCODER_MODEL = RERANK_STAGE1_MODEL
RERANK_STAGE1_KEEP = int(os.getenv("RERANK_STAGE1_KEEP", "14"))
RERANK_K_AFTER = int(os.getenv("RERANK_K_AFTER", "8"))
RERANK_MIN_SCORE = float(os.getenv("RERANK_MIN_SCORE", "0.02"))
RERANK_DEDUP_BY_URL = False
ANSWER_MIN_SCORE = float(os.getenv("ANSWER_MIN_SCORE", "0.03"))

# --- LLM (cloud DeepSeek) ---------------------------------------------------
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")     # docs Q&A
# review model — deepseek-reasoner (deeper analysis); fallback deepseek-chat
REVIEW_MODEL = os.getenv("REVIEW_MODEL", "deepseek-reasoner")

# --- review behaviour -------------------------------------------------------
# severities that make the CI gate fail (block merge)
GATE_FAIL_SEVERITIES = set(
    os.getenv("GATE_FAIL_SEVERITIES", "critical").split(","))
MAX_DIFF_BYTES = int(os.getenv("MAX_DIFF_BYTES", "60000"))   # cap diff sent to LLM
REVIEW_CONTEXT_K = int(os.getenv("REVIEW_CONTEXT_K", "8"))   # RAG chunks in prompt
