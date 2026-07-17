#!/usr/bin/env python3
"""Support assistant core: RAG knowledge base + ticket context (via MCP) → answer.

answer(question, ticket_id):
  1. pull the ticket + user THROUGH MCP (ticket_get / user_get) — the task's
     requirement that ticket data comes via MCP;
  2. retrieve the knowledge base (FAQ + docs) with a query built from the question
     AND the ticket subject/description;
  3. ask DeepSeek for an answer grounded in the KB ([Sn] citations) and tailored to
     the ticket/user situation (app type, described problem). Honest "not in KB"
     when the sources don't cover it.
"""

from __future__ import annotations

import json

import numpy as np

from . import config
from . import rag
from .llm_client import LLMClient
from .mcp_client import SyncMCP

_SYS = (
    "Ты — ассистент службы поддержки продукта sso-auth0 (помощник по подключению "
    "приложений к Auth0). Отвечай на вопрос пользователя, ОПИРАЯСЬ ТОЛЬКО на базу "
    "знаний (FAQ + документация) ниже. Если дан КОНТЕКСТ ТИКЕТА и пользователя — "
    "адаптируй ответ под конкретную ситуацию (тип приложения, описанную проблему), "
    "обращайся к деталям тикета. Ставь цитаты [Sn] после утверждений, взятых из "
    "базы. Если в базе нет ответа — честно скажи об этом, не выдумывай, и в САМОМ "
    "КОНЦЕ ответа добавь ОТДЕЛЬНОЙ строкой ровно `[[NO_ANSWER]]` (этот маркер "
    "означает эскалацию инженеру). Если ответ в базе есть — маркер НЕ добавляй. "
    "Пиши на языке вопроса, дружелюбно и по делу; давай конкретные шаги."
)

NO_ANSWER = "[[NO_ANSWER]]"

REFUSAL = ("В базе знаний поддержки нет ответа на этот вопрос. "
           "Уточните запрос или эскалируйте тикет инженеру.")


class SupportAssistant:
    def __init__(self, mcp: SyncMCP | None = None, llm: LLMClient | None = None) -> None:
        self._own_mcp = mcp is None
        self._mcp = mcp or SyncMCP()          # spawns ticket_server.py (stdio)
        self._llm = llm or LLMClient(config.DEEPSEEK_API_KEY,
                                     base_url=config.DEEPSEEK_BASE_URL, log_bodies=False)

    # --- ticket/user context via MCP ---------------------------------------
    def _mcp_json(self, tool: str, args: dict) -> dict | None:
        try:
            data = json.loads(self._mcp.call(tool, args))
        except Exception:  # noqa: BLE001
            return None
        return None if (isinstance(data, dict) and data.get("error")) else data

    def context(self, ticket_id: str | None) -> tuple[dict | None, dict | None]:
        if not ticket_id:
            return None, None
        ticket = self._mcp_json("ticket_get", {"id": ticket_id})
        user = None
        if ticket and ticket.get("user"):
            user = self._mcp_json("user_get", {"id": ticket["user"]})
        return ticket, user

    # --- knowledge base retrieval ------------------------------------------
    @staticmethod
    def _kb(query: str) -> list[dict]:
        cands = rag.retrieve(query, k_before=config.RETRIEVE_K_BEFORE)
        if not cands:
            return []
        if config.RERANK_ENABLED:
            try:
                from rerank import rerank
                kept = rerank(query, cands)
                if kept:
                    return kept
            except Exception:  # noqa: BLE001
                pass
        return [c for c in cands[:config.RERANK_K_AFTER] if c["cos_score"] >= 0.28]

    @staticmethod
    def _kb_block(sources: list[dict]) -> str:
        out = []
        for i, s in enumerate(sources, 1):
            head = s.get("title") or s["url"]
            out.append(f"[S{i}] {head} · {s['url']}\n{s['text']}")
        return "\n\n".join(out)

    @staticmethod
    def _ticket_block(ticket: dict | None, user: dict | None) -> str:
        if not ticket:
            return "(тикет не выбран — общий вопрос)"
        lines = [f"Тикет {ticket.get('id')}: {ticket.get('subject')}",
                 f"Статус: {ticket.get('status')} · Приоритет: {ticket.get('priority')}"
                 f" · Тип приложения: {ticket.get('app_type') or '—'}",
                 f"Описание: {ticket.get('description')}"]
        if user:
            lines.append(f"Пользователь: {user.get('name')} <{user.get('email')}>"
                         f" · план {user.get('plan') or '—'} · приложение "
                         f"{user.get('app') or '—'}")
        return "\n".join(lines)

    # --- main ---------------------------------------------------------------
    def answer(self, question: str, ticket_id: str | None = None,
               temperature: float = 0.2) -> dict:
        ticket, user = self.context(ticket_id)
        query = question
        if ticket:
            query = f"{question} {ticket.get('subject','')} {ticket.get('description','')}"
        sources = self._kb(query.strip())
        if not sources:
            return {"answer": REFUSAL, "sources": [], "ticket": ticket, "user": user,
                    "refused": True, "usage": {}}
        msgs = [
            {"role": "system", "content": _SYS},
            {"role": "user", "content":
                f"КОНТЕКСТ ТИКЕТА:\n{self._ticket_block(ticket, user)}\n\n"
                f"БАЗА ЗНАНИЙ:\n{self._kb_block(sources)}\n\n"
                f"ВОПРОС: {question}\n\n"
                "Ответь по базе знаний с цитатами [Sn], с учётом контекста тикета."},
        ]
        res = self._llm.chat(msgs, model=config.DEEPSEEK_MODEL, temperature=temperature)
        # the model appends [[NO_ANSWER]] when the KB doesn't cover the question
        text = res.content or ""
        refused = NO_ANSWER in text
        text = text.replace(NO_ANSWER, "").strip()
        labeled = [{"label": f"S{i}", "url": s["url"], "title": s.get("title", ""),
                    "score": round(s.get("rerank_score", s.get("cos_score", 0.0)), 3)}
                   for i, s in enumerate(sources, 1)]
        return {"answer": text, "sources": labeled, "ticket": ticket,
                "user": user, "refused": refused, "usage": res.usage}

    def escalate(self, question: str, ticket: dict | None = None) -> dict | None:
        """Create a support ticket (via MCP) when the KB has no answer."""
        subject = f"Эскалация: {question.strip()[:80]}"
        desc = ("Пользователь задал вопрос, на который в базе знаний нет ответа — "
                "нужен инженер.\n\nВопрос: " + question.strip())
        if ticket:
            desc += (f"\n\nСвязано с тикетом {ticket.get('id')}: "
                     f"{ticket.get('subject')}")
        user = ticket.get("user") if ticket else ""
        return self._mcp_json("ticket_create",
                              {"subject": subject, "description": desc,
                               "user": user or "", "priority": "high"})

    def list_tickets(self) -> list[dict]:
        data = self._mcp_json("ticket_list", {"limit": 100}) or {}
        return data.get("tickets", [])

    def close(self) -> None:
        if self._own_mcp:
            self._mcp.close()


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Support assistant (DeepSeek + RAG + MCP).")
    ap.add_argument("question")
    ap.add_argument("--ticket", help="ticket id for context (e.g. T-1001)")
    ns = ap.parse_args()
    a = SupportAssistant()
    try:
        r = a.answer(ns.question, ns.ticket)
        if r["ticket"]:
            print(f"[тикет {r['ticket']['id']}: {r['ticket']['subject']}]\n")
        print(r["answer"])
        if r["sources"]:
            print("\nИсточники:", "  ".join(f"[{s['label']}] {s['url']}" for s in r["sources"]))
    finally:
        a.close()
