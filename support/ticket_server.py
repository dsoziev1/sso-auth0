#!/usr/bin/env python3
"""MCP server exposing ticket/user tools to the support assistant.

Read-only tools over the configured ticket store (JSON or ServiceNow). The
assistant reaches tickets ONLY through these MCP tools (the task's requirement:
"connect a CRM or a JSON of users/tickets through MCP").

Tools: ticket_list, ticket_get, ticket_search, user_get.
Built on the day20/day31 mcpbase (stdio by default, --http optional).
"""

from __future__ import annotations

import mcpbase
from ticketstore import make_store

logger = mcpbase.make_logger("tickets")
_store = None


def store():
    global _store
    if _store is None:
        _store = make_store()
    return _store


def ticket_list(args: dict) -> dict:
    tickets = store().list_tickets(int(args.get("limit", 50)))
    return {"count": len(tickets), "tickets": tickets}


def ticket_get(args: dict) -> dict:
    tid = args.get("id")
    if not tid:
        return {"error": "id is required"}
    t = store().get_ticket(tid)
    return t or {"error": f"ticket not found: {tid}"}


def ticket_search(args: dict) -> dict:
    hits = store().search_tickets(args.get("query", ""), int(args.get("limit", 10)))
    return {"count": len(hits), "tickets": hits}


def user_get(args: dict) -> dict:
    uid = args.get("id")
    if not uid:
        return {"error": "id is required"}
    u = store().get_user(uid)
    return u or {"error": f"user not found: {uid}"}


def ticket_create(args: dict) -> dict:
    """Create a support ticket (escalation). The ONLY write tool."""
    subject = args.get("subject")
    if not subject:
        return {"error": "subject is required"}
    return store().create_ticket(subject, args.get("description", ""),
                                 args.get("user", ""), args.get("priority", "medium"))


TOOLS = [
    mcpbase.Tool("ticket_list", "List support tickets (brief). Arg: limit.",
                 {"type": "object", "properties": {"limit": {"type": "integer"}},
                  "additionalProperties": False}, ticket_list),
    mcpbase.Tool("ticket_get", "Get one ticket by id (full details).",
                 {"type": "object", "properties": {"id": {"type": "string"}},
                  "required": ["id"], "additionalProperties": False}, ticket_get),
    mcpbase.Tool("ticket_search", "Search tickets by text in subject/description.",
                 {"type": "object", "properties": {"query": {"type": "string"},
                  "limit": {"type": "integer"}}, "required": ["query"],
                  "additionalProperties": False}, ticket_search),
    mcpbase.Tool("user_get", "Get a user/customer by id.",
                 {"type": "object", "properties": {"id": {"type": "string"}},
                  "required": ["id"], "additionalProperties": False}, user_get),
    mcpbase.Tool("ticket_create",
                 "Create a support ticket (used to escalate when the assistant "
                 "cannot answer from the knowledge base).",
                 {"type": "object", "properties": {
                     "subject": {"type": "string"}, "description": {"type": "string"},
                     "user": {"type": "string"}, "priority": {"type": "string"}},
                  "required": ["subject"], "additionalProperties": False},
                 ticket_create, read_only=False),
]


if __name__ == "__main__":
    mcpbase.run(mcpbase.build_server("support-tickets", TOOLS, logger),
                logger, default_port=8840)
