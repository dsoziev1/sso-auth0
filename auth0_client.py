#!/usr/bin/env python3
"""Transport to the Auth0 Management API v2.

Responsibilities only:
  1. Obtain an M2M access token (client-credentials grant) and cache it.
  2. Send GET/POST/PATCH/PUT/DELETE requests to the Management API.

Every HTTP exchange (request AND response, headers + body) can be logged in full
with all secrets masked (see logutil). Logs go to stderr.

Ported from deepseek-cli-day20/auth0_client.py.
"""

from __future__ import annotations

import logging
import sys
import time

import httpx

import logutil
from config import Auth0Config

logger = logging.getLogger("auth0.mgmt")
if not logger.handlers:
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(logging.Formatter("%(asctime)s [auth0] %(message)s", "%H:%M:%S"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)
    logger.propagate = False


class Auth0Error(Exception):
    """Readable Auth0 request error (token, network, non-2xx response)."""


class Auth0Client:
    """Management API v2 client. Lazily fetches and caches the M2M token."""

    def __init__(self, cfg: Auth0Config, timeout: float = 30.0) -> None:
        self._cfg = cfg
        self._http = httpx.Client(timeout=timeout)
        self._token: str | None = None
        self._token_exp: float = 0.0

    # --- token ---------------------------------------------------------------
    def _fetch_token(self) -> None:
        body = {
            "grant_type": "client_credentials",
            "client_id": self._cfg.client_id,
            "client_secret": self._cfg.client_secret,
            "audience": self._cfg.audience,
        }
        try:
            resp = self._http.post(self._cfg.token_url, json=body)
            _log_exchange("sso-auth0 -> Auth0 (token)", resp.request, resp)
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            detail = _safe_detail(e.response)
            raise Auth0Error(
                f"Failed to obtain Auth0 token (HTTP {e.response.status_code}): {detail}. "
                "Check that the M2M application is authorized for the Management API v2."
            ) from e
        except httpx.HTTPError as e:
            raise Auth0Error(f"Network error while obtaining token: {e}") from e

        data = resp.json()
        self._token = data["access_token"]
        self._token_exp = time.time() + int(data.get("expires_in", 3600)) - 60

    def _ensure_token(self) -> str:
        if not self._token or time.time() >= self._token_exp:
            self._fetch_token()
        assert self._token is not None
        return self._token

    # --- requests ------------------------------------------------------------
    _ALLOWED = {"GET", "POST", "PATCH", "PUT", "DELETE"}

    def request(self, method: str, path: str,
                params: dict | None = None, body: dict | None = None):
        """Send a request to the Management API. Retries 429 with backoff."""
        method = method.upper()
        if method not in self._ALLOWED:
            raise Auth0Error(f"Method {method} is not supported.")
        token = self._ensure_token()
        url = self._cfg.api_base + path
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        is_write = method != "GET"
        resp = None
        for attempt in range(6):
            try:
                resp = self._http.request(
                    method, url, params=clean,
                    json=body if is_write else None,
                    headers={"Authorization": f"Bearer {token}"},
                )
            except httpx.HTTPError as e:
                logger.info("xxx NETWORK ERROR on %s %s: %s", method, path, e)
                raise Auth0Error(f"Network error on {method} {path}: {e}") from e
            if resp.status_code == 429 and attempt < 5:
                wait = _retry_after(resp)
                logger.info("429 rate-limited on %s %s — waiting %.1fs (attempt %d)",
                            method, path, wait, attempt + 1)
                time.sleep(wait)
                continue
            break
        _log_exchange("sso-auth0 -> Auth0 API", resp.request, resp)
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            detail = _safe_detail(e.response)
            raise Auth0Error(
                f"Auth0 returned HTTP {e.response.status_code} on {method} {path}: {detail}"
            ) from e

        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError:
            return {"raw": resp.text}

    def get(self, path: str, params: dict | None = None):
        return self.request("GET", path, params=params)

    def close(self) -> None:
        self._http.close()


def _retry_after(resp: httpx.Response) -> float:
    ra = resp.headers.get("retry-after")
    if ra:
        try:
            return min(30.0, max(1.0, float(ra)))
        except ValueError:
            pass
    reset = resp.headers.get("x-ratelimit-reset")
    if reset:
        try:
            return min(30.0, max(1.0, float(reset) - time.time()))
        except ValueError:
            pass
    return 2.0


def _log_exchange(label: str, req: httpx.Request, resp: httpx.Response) -> None:
    logger.info(
        "\n>>>>>>>> HTTP REQUEST  [%s] >>>>>>>>\n"
        "%s %s\nHeaders:\n%s\nBody:\n%s\n"
        "<<<<<<<< HTTP RESPONSE [Auth0 -> sso-auth0] <<<<<<<<\n"
        "HTTP %s %s\nHeaders:\n%s\nBody:\n%s\n"
        "========================================",
        label,
        req.method, str(req.url),
        logutil.format_headers(req.headers),
        logutil.format_body(req.content),
        resp.status_code, resp.reason_phrase,
        logutil.format_headers(resp.headers),
        logutil.format_body(resp.text),
    )


def _safe_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            return data.get("error_description") or data.get("message") or str(data)
        return str(data)
    except ValueError:
        return (resp.text or "")[:300] or "(empty body)"
