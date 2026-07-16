#!/usr/bin/env python3
"""Shared Auth0 helpers: lazy client/config singletons, resolvers, JWT decode.

Ported from deepseek-cli-day20/a0.py, trimmed to what sso-auth0 needs.
"""

from __future__ import annotations

import base64
import json

import httpx

from auth0_client import Auth0Client
from config import Auth0Config, load_config

_cfg: Auth0Config | None = None
_client: Auth0Client | None = None


def cfg() -> Auth0Config:
    global _cfg
    if _cfg is None:
        _cfg = load_config()
    return _cfg


def client() -> Auth0Client:
    global _client
    if _client is None:
        _client = Auth0Client(cfg())
    return _client


def find_client(id_or_name: str) -> dict | None:
    """Resolve an application by client_id or exact name (None if not found)."""
    c = client()
    if not id_or_name.startswith(("dev-", "http")) and len(id_or_name) >= 20 and " " not in id_or_name:
        # looks like a client_id
        try:
            return c.request("GET", f"/clients/{id_or_name}",
                             {"fields": "client_id,name,app_type,callbacks,client_secret"})
        except Exception:  # noqa: BLE001 - fall through to name search
            pass
    clients = c.request("GET", "/clients",
                        {"per_page": 100, "fields": "client_id,name,app_type,callbacks"})
    for cl in clients:
        if cl.get("name") == id_or_name or cl.get("client_id") == id_or_name:
            return cl
    return None


def find_connection(name: str) -> dict | None:
    """Resolve a database connection by name (None if not found)."""
    conns = client().request("GET", "/connections",
                             {"per_page": 100, "strategy": "auth0"})
    for cn in conns:
        if cn.get("name") == name:
            return cn
    return None


def get_token(client_id: str, client_secret: str, audience: str) -> dict:
    """Client-credentials token for an API audience. Raw token response."""
    r = httpx.post(f"https://{cfg().domain}/oauth/token", timeout=30, json={
        "grant_type": "client_credentials", "client_id": client_id,
        "client_secret": client_secret, "audience": audience})
    if r.status_code != 200:
        raise ValueError(f"token request failed: HTTP {r.status_code} {r.text[:200]}")
    return r.json()


def decode_jwt(token: str) -> dict:
    """Decode a JWT payload WITHOUT verifying the signature (inspection only)."""
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def token_scopes(token: str) -> list[str]:
    claims = decode_jwt(token)
    return sorted((claims.get("scope") or "").split())
