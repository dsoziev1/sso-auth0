#!/usr/bin/env python3
"""Real Auth0 provisioning for sso-auth0.

Creates genuine registrations in the connected Auth0 tenant via the Management
API so a downloaded sample app works immediately:

  • create_app(app_type, name, callbacks, ...) — registers a client
      spa / native  -> public client, Authorization Code + PKCE, NO secret
      regular_web    -> confidential client (secret), Auth Code
      non_interactive-> M2M (client_credentials), secret + demo API + grant
  • a dedicated database connection `sso-auth0-db` is kept enabled for every
    interactive app we create, so Universal Login accepts sign-up / login
    (this was a real blocker in earlier projects: a client with no enabled
    connection cannot log anyone in).
  • ensure_demo_api() + a client-grant give M2M tokens real scopes to verify.
  • idempotent (resources are prefixed `sso-auth0-*` and looked up by name);
    cleanup() removes everything (or a single app).

State is tracked in `.sso_state.json` (gitignored) because the Management API
does not return `enabled_clients` on read — we own the connection and manage
its enabled-clients list from state.

Grant table ported from deepseek-cli-day20/client_server.py::_APP.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import a0
from auth0_client import Auth0Error

_HERE = Path(__file__).resolve().parent
_STATE = _HERE / ".sso_state.json"

PREFIX = "sso-auth0"
DB_CONN = f"{PREFIX}-db"
DEMO_API_NAME = f"{PREFIX}-demo-api"
DEMO_API_IDENTIFIER = "https://sso-auth0-demo/api"
DEMO_SCOPES = ["read:items", "write:items"]

# app_type -> (grant_types, token_endpoint_auth_method). None => confidential.
_APP = {
    "non_interactive": (["client_credentials"], None),                                  # M2M
    "regular_web":     (["authorization_code", "refresh_token", "client_credentials"], None),
    "spa":             (["authorization_code", "refresh_token"], "none"),               # public, PKCE
    "native":          (["authorization_code", "refresh_token"], "none"),               # mobile, PKCE
}

_INTERACTIVE = {"spa", "native", "regular_web"}  # need a DB connection enabled


# --------------------------------------------------------------------------- state
def _load_state() -> dict:
    if _STATE.is_file():
        try:
            return json.loads(_STATE.read_text())
        except (ValueError, OSError):
            pass
    return {"apps": {}, "connection": None, "demo_api": None}


def _save_state(st: dict) -> None:
    _STATE.write_text(json.dumps(st, indent=2))


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return s or "app"


def _prefixed(name: str) -> str:
    slug = _slug(name)
    return name if slug.startswith(PREFIX) else f"{PREFIX}-{slug}"


# --------------------------------------------------------------------------- connection
def _ensure_connection(st: dict) -> str:
    """Ensure the dedicated DB connection exists; return its id."""
    if (st.get("connection") or {}).get("id"):
        # verify it still exists
        try:
            a0.client().request("GET", f"/connections/{st['connection']['id']}",
                                {"fields": "id,name"})
            return st["connection"]["id"]
        except Auth0Error:
            st["connection"] = None
    existing = a0.find_connection(DB_CONN)
    if existing:
        st["connection"] = {"id": existing["id"], "name": DB_CONN}
        _save_state(st)
        return existing["id"]
    conn = a0.client().request("POST", "/connections", body={
        "name": DB_CONN,
        "strategy": "auth0",
        "options": {"disable_signup": False},     # let sample users self-register
    })
    st["connection"] = {"id": conn["id"], "name": DB_CONN}
    _save_state(st)
    return conn["id"]


def _sync_enabled_clients(st: dict) -> None:
    """Enable the DB connection for every interactive app we track.

    This tenant's API manages connection↔client links via the dedicated
    `PATCH /connections/{id}/clients` endpoint (an additive merge of
    {client_id, status} objects); the legacy `enabled_clients` field on the
    connection is rejected on PATCH. We send status=True for all our
    interactive apps (idempotent).
    """
    conn_id = (st.get("connection") or {}).get("id")
    if not conn_id:
        return
    interactive_ids = [cid for cid, meta in st["apps"].items()
                       if meta.get("app_type") in _INTERACTIVE]
    if not interactive_ids:
        return
    a0.client().request(
        "PATCH", f"/connections/{conn_id}/clients",
        body=[{"client_id": cid, "status": True} for cid in interactive_ids])


# --------------------------------------------------------------------------- demo API (M2M)
def _ensure_demo_api(st: dict) -> dict:
    """Ensure the demo resource server exists (for M2M scope verification)."""
    if (st.get("demo_api") or {}).get("identifier"):
        return st["demo_api"]
    servers = a0.client().request("GET", "/resource-servers", {"per_page": 100})
    existing = next((s for s in servers if s.get("identifier") == DEMO_API_IDENTIFIER), None)
    if not existing:
        existing = a0.client().request("POST", "/resource-servers", body={
            "name": DEMO_API_NAME,
            "identifier": DEMO_API_IDENTIFIER,
            "signing_alg": "RS256",
            "scopes": [{"value": s, "description": s} for s in DEMO_SCOPES],
        })
    st["demo_api"] = {"id": existing["id"], "identifier": DEMO_API_IDENTIFIER,
                      "scopes": DEMO_SCOPES}
    _save_state(st)
    return st["demo_api"]


def _grant_client(client_id: str, api_identifier: str, scopes: list[str]) -> None:
    """Give a client access to an API with scopes (idempotent client-grant)."""
    grants = a0.client().request("GET", "/client-grants",
                                 {"client_id": client_id, "per_page": 100})
    existing = next((g for g in grants if g.get("audience") == api_identifier), None)
    if existing:
        a0.client().request("PATCH", f"/client-grants/{existing['id']}",
                            body={"scope": scopes})
    else:
        a0.client().request("POST", "/client-grants", body={
            "client_id": client_id, "audience": api_identifier, "scope": scopes})


# --------------------------------------------------------------------------- create
def create_app(app_type: str, name: str,
               callbacks: list[str] | None = None,
               logout_urls: list[str] | None = None,
               web_origins: list[str] | None = None,
               description: str = "") -> dict:
    """Create (or reuse) a real Auth0 application. Returns a config dict.

    For confidential apps (regular_web / non_interactive) the returned dict
    includes `client_secret` — the caller must write it to the sample's .env,
    never into source (invariant no_secrets_on_client).
    """
    if app_type not in _APP:
        raise ValueError(f"app_type must be one of {sorted(_APP)}")
    grants, auth_method = _APP[app_type]
    st = _load_state()
    client_name = _prefixed(name)

    # reuse by name (idempotent); confidential apps must rotate to get a usable secret
    clients = a0.client().request("GET", "/clients",
                                  {"per_page": 100, "fields": "client_id,name,app_type"})
    existing = next((c for c in clients if c.get("name") == client_name), None)

    body = {
        "name": client_name,
        "app_type": app_type,
        "grant_types": grants,
        "description": description or f"sso-auth0 generated {app_type} app",
    }
    if callbacks:
        body["callbacks"] = callbacks
    if logout_urls:
        body["allowed_logout_urls"] = logout_urls
    if web_origins:
        body["web_origins"] = web_origins
        body["allowed_origins"] = web_origins

    if existing:
        client_id = existing["client_id"]
        a0.client().request("PATCH", f"/clients/{client_id}",
                            body={k: v for k, v in body.items() if k != "app_type"})
        secret = None
        if auth_method is None:  # confidential -> need the secret; rotate to obtain it
            rot = a0.client().request("POST", f"/clients/{client_id}/rotate-secret")
            secret = rot.get("client_secret")
    else:
        if auth_method:
            body["token_endpoint_auth_method"] = auth_method
        created = a0.client().request("POST", "/clients", body=body)
        client_id = created["client_id"]
        secret = created.get("client_secret") if auth_method is None else None

    st["apps"][client_id] = {"name": client_name, "app_type": app_type,
                             "callbacks": callbacks or []}
    _save_state(st)

    result = {
        "client_id": client_id,
        "name": client_name,
        "app_type": app_type,
        "domain": a0.cfg().domain,
        "callbacks": callbacks or [],
        "logout_urls": logout_urls or [],
        "public_client": auth_method == "none",
    }

    # interactive apps: enable the DB connection so login works
    if app_type in _INTERACTIVE:
        _ensure_connection(st)
        _sync_enabled_clients(st)
        result["connection"] = DB_CONN

    # M2M: demo API + grant + audience so tokens carry real scopes
    if app_type == "non_interactive":
        api = _ensure_demo_api(st)
        _grant_client(client_id, api["identifier"], DEMO_SCOPES)
        result["audience"] = api["identifier"]
        result["scopes"] = DEMO_SCOPES

    if secret:
        result["client_secret"] = secret
    return result


# --------------------------------------------------------------------------- cleanup
def cleanup(client_id: str | None = None) -> dict:
    """Delete a single provisioned app, or ALL sso-auth0-* resources."""
    st = _load_state()
    deleted = []

    if client_id:
        try:
            a0.client().request("DELETE", f"/clients/{client_id}")
            deleted.append(client_id)
        except Auth0Error:
            pass
        st["apps"].pop(client_id, None)
        _save_state(st)
        _sync_enabled_clients(st)
        return {"deleted_clients": deleted}

    # full cleanup: every client whose name starts with the prefix
    clients = a0.client().request("GET", "/clients",
                                  {"per_page": 100, "fields": "client_id,name"})
    for c in clients:
        if (c.get("name") or "").startswith(PREFIX):
            try:
                a0.client().request("DELETE", f"/clients/{c['client_id']}")
                deleted.append(c["name"])
            except Auth0Error:
                pass
    # connection
    conn = a0.find_connection(DB_CONN)
    conn_deleted = None
    if conn:
        try:
            a0.client().request("DELETE", f"/connections/{conn['id']}")
            conn_deleted = DB_CONN
        except Auth0Error:
            pass
    # demo API
    api_deleted = None
    servers = a0.client().request("GET", "/resource-servers", {"per_page": 100})
    for s in servers:
        if s.get("identifier") == DEMO_API_IDENTIFIER:
            try:
                a0.client().request("DELETE", f"/resource-servers/{s['id']}")
                api_deleted = DEMO_API_NAME
            except Auth0Error:
                pass
    _save_state({"apps": {}, "connection": None, "demo_api": None})
    return {"deleted_clients": deleted, "deleted_connection": conn_deleted,
            "deleted_api": api_deleted}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
        print(json.dumps(cleanup(), indent=2))
    else:
        print("usage: python3 provisioning.py cleanup")
