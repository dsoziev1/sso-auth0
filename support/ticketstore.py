#!/usr/bin/env python3
"""Pluggable ticket/user store behind a common interface.

The support assistant reads tickets/users ONLY through the MCP server
(ticket_server.py), which in turn uses one of these stores — selected by
config.TICKET_BACKEND:
  • JsonStore       — local data/tickets.json + data/users.json (default, offline)
  • ServiceNowStore — live ServiceNow incidents (crm_servicenow)

Both return the same ticket shape:
  {id, subject, description, status, priority, user, app_type, created}
so the assistant is backend-agnostic.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import config


class JsonStore:
    def __init__(self) -> None:
        self._tickets = json.loads(config.TICKETS_JSON.read_text(encoding="utf-8"))
        users = json.loads(config.USERS_JSON.read_text(encoding="utf-8"))
        self._users = {u["id"]: u for u in users}

    def list_tickets(self, limit: int = 50) -> list[dict]:
        return [self._brief(t) for t in self._tickets[:limit]]

    def get_ticket(self, ticket_id: str) -> dict | None:
        return next((t for t in self._tickets if t["id"] == ticket_id), None)

    def search_tickets(self, query: str, limit: int = 10) -> list[dict]:
        q = (query or "").lower()
        hits = [t for t in self._tickets
                if q in (t.get("subject", "") + " " + t.get("description", "")).lower()]
        return [self._brief(t) for t in hits[:limit]]

    def get_user(self, user_id: str) -> dict | None:
        return self._users.get(user_id)

    def create_ticket(self, subject: str, description: str, user: str = "",
                      priority: str = "medium") -> dict:
        nums = [int(t["id"].split("-")[1]) for t in self._tickets
                if t["id"].startswith("T-") and t["id"].split("-")[-1].isdigit()]
        ticket = {
            "id": f"T-{(max(nums) + 1) if nums else 2001}",
            "subject": subject, "description": description, "status": "open",
            "priority": priority, "user": user or "", "app_type": "",
            "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        self._tickets.append(ticket)
        config.TICKETS_JSON.write_text(
            json.dumps(self._tickets, ensure_ascii=False, indent=2), encoding="utf-8")
        return ticket

    @staticmethod
    def _brief(t: dict) -> dict:
        return {k: t.get(k) for k in ("id", "subject", "status", "priority",
                                      "user", "app_type", "created")}


class ServiceNowStore:
    """Live ServiceNow incidents via the Table API (read-only)."""

    def __init__(self) -> None:
        import crm_servicenow
        self._sn = crm_servicenow
        if not (config.SERVICENOW_INSTANCE and config.SERVICENOW_USER
                and config.SERVICENOW_PASSWORD):
            raise RuntimeError(
                "TICKET_BACKEND=servicenow, но SERVICENOW_INSTANCE/USER/PASSWORD "
                "не заданы в .env (см. .env.example / docs/USAGE.md).")

    def list_tickets(self, limit: int = 50) -> list[dict]:
        return self._sn.list_incidents(limit)

    def get_ticket(self, ticket_id: str) -> dict | None:
        return self._sn.get_incident(ticket_id)

    def search_tickets(self, query: str, limit: int = 10) -> list[dict]:
        return self._sn.search_incidents(query, limit)

    def get_user(self, user_id: str) -> dict | None:
        return self._sn.get_user(user_id)

    def create_ticket(self, subject: str, description: str, user: str = "",
                      priority: str = "medium") -> dict:
        pmap = {"critical": "1", "high": "2", "medium": "3", "low": "4"}
        return self._sn.create_incident(subject, description,
                                        priority=pmap.get(priority, "3"),
                                        caller_id=user or "")


def make_store():
    if config.TICKET_BACKEND == "servicenow":
        return ServiceNowStore()
    return JsonStore()
