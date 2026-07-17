#!/usr/bin/env python3
"""ServiceNow Table API adapter (read-only) — the "professional" ticket backend.

Reads Incident records via the Table API with Basic auth and maps them to the
common ticket shape used across the app. Enabled with TICKET_BACKEND=servicenow
and SERVICENOW_INSTANCE/USER/PASSWORD in .env. A free Personal Developer Instance
(https://developer.service-now.com) provides a real instance; setup steps are in
docs/USAGE.md.
"""

from __future__ import annotations

import base64

import httpx

import config

# ServiceNow numeric codes → readable
_STATE = {"1": "new", "2": "in_progress", "3": "on_hold",
          "6": "resolved", "7": "closed", "8": "canceled"}
_PRIORITY = {"1": "critical", "2": "high", "3": "medium", "4": "low", "5": "low"}


def _headers() -> dict:
    tok = base64.b64encode(
        f"{config.SERVICENOW_USER}:{config.SERVICENOW_PASSWORD}".encode()).decode()
    return {"Authorization": f"Basic {tok}", "Accept": "application/json"}


def _base() -> str:
    return f"https://{config.SERVICENOW_INSTANCE}/api/now/table"


def _ref(v):
    """A ServiceNow reference field is {'value':id,'link':...} or a plain string."""
    return v.get("value") if isinstance(v, dict) else v


def map_incident(r: dict) -> dict:
    """ServiceNow incident record → common ticket shape."""
    return {
        "id": r.get("number", ""),
        "subject": r.get("short_description", ""),
        "description": r.get("description", ""),
        "status": _STATE.get(str(r.get("state", "")), r.get("state", "")),
        "priority": _PRIORITY.get(str(r.get("priority", "")), r.get("priority", "")),
        "user": _ref(r.get("caller_id")) or "",
        "app_type": r.get("category", ""),
        "created": r.get("sys_created_on", ""),
        "sys_id": r.get("sys_id", ""),
    }


def map_user(r: dict) -> dict:
    return {
        "id": r.get("sys_id", ""),
        "name": r.get("name", "") or f"{r.get('first_name','')} {r.get('last_name','')}".strip(),
        "email": r.get("email", ""),
        "plan": "", "tenant": "", "app": "", "app_type": "",
    }


def _get(path: str, params: dict) -> list[dict]:
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{_base()}/{path}", params=params, headers=_headers())
        r.raise_for_status()
        return r.json().get("result", [])


def list_incidents(limit: int = 50) -> list[dict]:
    rows = _get(config.SERVICENOW_TABLE,
                {"sysparm_limit": limit, "sysparm_display_value": "false",
                 "sysparm_query": "ORDERBYDESCsys_created_on"})
    return [map_incident(r) for r in rows]


def get_incident(number: str) -> dict | None:
    rows = _get(config.SERVICENOW_TABLE,
                {"sysparm_query": f"number={number}", "sysparm_limit": 1,
                 "sysparm_display_value": "false"})
    return map_incident(rows[0]) if rows else None


def search_incidents(query: str, limit: int = 10) -> list[dict]:
    q = f"short_descriptionLIKE{query}^ORdescriptionLIKE{query}"
    rows = _get(config.SERVICENOW_TABLE,
                {"sysparm_query": q, "sysparm_limit": limit,
                 "sysparm_display_value": "false"})
    return [map_incident(r) for r in rows]


def create_incident(short_description: str, description: str,
                    priority: str = "2", caller_id: str = "") -> dict:
    """Create an incident (write). Used for seeding demo tickets, not exposed via MCP."""
    body = {"short_description": short_description, "description": description,
            "priority": priority}
    if caller_id:
        body["caller_id"] = caller_id
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{_base()}/{config.SERVICENOW_TABLE}", json=body,
                   headers={**_headers(), "Content-Type": "application/json"})
        r.raise_for_status()
        return map_incident(r.json().get("result", {}))


def delete_incident(sys_id: str) -> None:
    """Delete an incident by sys_id (cleanup for demo tickets)."""
    with httpx.Client(timeout=30) as c:
        r = c.delete(f"{_base()}/{config.SERVICENOW_TABLE}/{sys_id}", headers=_headers())
        r.raise_for_status()


def get_user(sys_id: str) -> dict | None:
    if not sys_id:
        return None
    rows = _get("sys_user", {"sysparm_query": f"sys_id={sys_id}", "sysparm_limit": 1,
                             "sysparm_display_value": "false"})
    return map_user(rows[0]) if rows else None
