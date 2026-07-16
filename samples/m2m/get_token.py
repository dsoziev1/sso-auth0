#!/usr/bin/env python3
"""Fetch a Machine-to-Machine access token (Client Credentials grant).

Confidential client: the client secret is read from .env, never hard-coded here
(policy no_secrets_on_client). Domain / client_id / audience are baked in.
"""
import os
import urllib.request
import json

from dotenv import load_dotenv

load_dotenv()

DOMAIN = "{{DOMAIN}}"
CLIENT_ID = "{{CLIENT_ID}}"
AUDIENCE = "{{AUDIENCE}}"
CLIENT_SECRET = os.environ["AUTH0_CLIENT_SECRET"]  # from .env


def get_token() -> dict:
    body = json.dumps({
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "audience": AUDIENCE,
    }).encode()
    req = urllib.request.Request(
        f"https://{DOMAIN}/oauth/token", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    tok = get_token()
    print(json.dumps(tok, indent=2))
