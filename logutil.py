#!/usr/bin/env python3
"""Small logging helper: format HTTP headers/bodies with secrets masked.

Used by auth0_client so a full request/response trace can be logged without
leaking Authorization headers, client_secret, tokens or passwords.
"""

from __future__ import annotations

import json
import re

_MASK = "***REDACTED***"

# header names whose value must never be logged
_SECRET_HEADERS = {"authorization", "cookie", "set-cookie", "x-api-key"}

# JSON keys whose value must be masked (case-insensitive)
_SECRET_KEYS = {
    "client_secret", "access_token", "refresh_token", "id_token",
    "password", "authorization", "secret", "cookie", "api_key",
}

# regex fallbacks for secrets embedded in free text
_PATTERNS = [
    re.compile(r'("client_secret"\s*:\s*")[^"]+(")'),
    re.compile(r'("access_token"\s*:\s*")[^"]+(")'),
    re.compile(r'("refresh_token"\s*:\s*")[^"]+(")'),
    re.compile(r'(Bearer\s+)[A-Za-z0-9._\-]+'),
]


def format_headers(headers) -> str:
    lines = []
    for k, v in dict(headers).items():
        if k.lower() in _SECRET_HEADERS:
            v = _MASK
        lines.append(f"  {k}: {v}")
    return "\n".join(lines) if lines else "  (none)"


def _mask_obj(obj):
    if isinstance(obj, dict):
        return {k: (_MASK if k.lower() in _SECRET_KEYS else _mask_obj(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_mask_obj(x) for x in obj]
    return obj


def format_body(body) -> str:
    if body is None:
        return "  (empty)"
    if isinstance(body, (bytes, bytearray)):
        try:
            body = body.decode("utf-8")
        except UnicodeDecodeError:
            return f"  <{len(body)} bytes binary>"
    text = body if isinstance(body, str) else str(body)
    if not text.strip():
        return "  (empty)"
    # try structured masking first
    try:
        parsed = json.loads(text)
        masked = _mask_obj(parsed)
        return "  " + json.dumps(masked, ensure_ascii=False, indent=2).replace("\n", "\n  ")
    except (ValueError, TypeError):
        pass
    for pat in _PATTERNS:
        text = pat.sub(lambda m: (m.group(1) + _MASK + (m.group(2) if m.lastindex and m.lastindex >= 2 else "")), text)
    return "  " + text[:2000]
