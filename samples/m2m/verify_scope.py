#!/usr/bin/env python3
"""Prove the M2M credentials actually yield the expected scopes.

Fetches a real token, decodes the JWT payload and checks the `scope` claim
against the scopes that were granted — proof by the token itself, not by config
(policy verify_tokens: never trust an unverified token; here we inspect claims).
"""
import base64
import json

from get_token import get_token

EXPECTED_SCOPES = {{SCOPES}}  # e.g. ["read:items", "write:items"]


def decode_payload(jwt: str) -> dict:
    payload = jwt.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


if __name__ == "__main__":
    tok = get_token()
    claims = decode_payload(tok["access_token"])
    got = sorted((claims.get("scope") or "").split())
    print("audience (aud):", claims.get("aud"))
    print("issuer  (iss):", claims.get("iss"))
    print("scopes in token:", got)
    print("scopes expected:", sorted(EXPECTED_SCOPES))
    ok = set(got) == set(EXPECTED_SCOPES)
    print("MATCH ✅" if ok else "MISMATCH ❌")
    raise SystemExit(0 if ok else 1)
