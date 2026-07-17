#!/usr/bin/env python3
"""Configuration for Day 33 — AI user-support assistant.

Answers product questions with RAG over a knowledge base (support FAQ + the
sso-auth0 docs) and tailors the answer to a ticket/user pulled THROUGH MCP.
Ticket backend is pluggable: local JSON (default, offline) or ServiceNow.
LLM is cloud DeepSeek; retrieval is local fastembed (offline).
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
DATA_DIR = HERE / "data"

# --- knowledge base (RAG corpus) --------------------------------------------
# product docs live in the sso-auth0 repo; the support FAQ is local
PRODUCT_PROJECT = Path(os.getenv("PRODUCT_PROJECT", str(HERE.parent))).resolve()
DOC_GLOBS = ["README.md", "docs/*.md"]          # from PRODUCT_PROJECT
FAQ_PATH = DATA_DIR / "faq.md"                   # local support FAQ
CORPUS_TITLE = "sso-auth0 support knowledge base (FAQ + docs)"

# --- local RAG index (gitignored) -------------------------------------------
INDEX_DIR = HERE / "index" / "kb"
CACHE_DIR = HERE / "cache"
CACHE_DIR.mkdir(exist_ok=True)

# --- chunking (sentence-based) ----------------------------------------------
CHUNK_TARGET = int(os.getenv("CHUNK_TARGET", "260"))
CHUNK_MIN = int(os.getenv("CHUNK_MIN", "160"))
CHUNK_MAX = int(os.getenv("CHUNK_MAX", "340"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "70"))

# --- embeddings (fastembed, local, offline) ---------------------------------
EMBEDDERS = {"fastembed": ("fastembed", "BAAI/bge-small-en-v1.5", 384)}
DEFAULT_EMBEDDER = "fastembed"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# --- retrieval + rerank -----------------------------------------------------
RETRIEVE_K_BEFORE = int(os.getenv("RETRIEVE_K_BEFORE", "24"))
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "1") != "0"
RERANK_STAGE1_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
RERANK_STAGE2_MODEL = "Xenova/ms-marco-MiniLM-L-12-v2"
CROSS_ENCODER_MODEL = RERANK_STAGE1_MODEL
RERANK_STAGE1_KEEP = int(os.getenv("RERANK_STAGE1_KEEP", "12"))
RERANK_K_AFTER = int(os.getenv("RERANK_K_AFTER", "6"))
RERANK_MIN_SCORE = float(os.getenv("RERANK_MIN_SCORE", "0.02"))
RERANK_DEDUP_BY_URL = False
ANSWER_MIN_SCORE = float(os.getenv("ANSWER_MIN_SCORE", "0.03"))

# --- LLM (cloud DeepSeek) ---------------------------------------------------
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# --- ticket backend (accessed only through MCP) -----------------------------
TICKET_BACKEND = os.getenv("TICKET_BACKEND", "json")   # json | servicenow
TICKETS_JSON = Path(os.getenv("TICKETS_JSON", str(DATA_DIR / "tickets.json")))
USERS_JSON = Path(os.getenv("USERS_JSON", str(DATA_DIR / "users.json")))

# ServiceNow (Table API, Basic auth) — used when TICKET_BACKEND=servicenow
SERVICENOW_INSTANCE = os.getenv("SERVICENOW_INSTANCE", "")   # devXXXXX.service-now.com
SERVICENOW_USER = os.getenv("SERVICENOW_USER", "")
SERVICENOW_PASSWORD = os.getenv("SERVICENOW_PASSWORD", "")
SERVICENOW_TABLE = os.getenv("SERVICENOW_TABLE", "incident")

# MCP server spawned as a stdio subprocess
MCP_SERVER = HERE / "ticket_server.py"
