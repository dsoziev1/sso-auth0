#!/usr/bin/env python3
"""Fill a sample template with real Auth0 values and produce a runnable zip.

SAMPLE_SPECS is the bridge between an advisor recommendation and provisioning:
it maps each sample id to the Auth0 app_type and the exact callback/logout/web
-origin URLs to register, so the downloaded sample "just works".

Secrets policy: for confidential samples (flask_web / node_express / m2m) the
real client secret is written to the sample's own `.env` (with a warning header
and an in-sample .gitignore) — NEVER substituted into source files
(policy no_secrets_on_client). Public samples (spa) carry no secret at all.
"""

from __future__ import annotations

import os
import secrets
import shutil
from pathlib import Path

_HERE = Path(__file__).resolve().parent
SAMPLES_DIR = _HERE / "samples"
BUILD_DIR = _HERE / "build"

_PORT = int(os.environ.get("SAMPLE_CALLBACK_PORT", "3000"))
_LOCAL = f"http://localhost:{_PORT}"

# sample id -> how to provision + how to fill it
SAMPLE_SPECS: dict[str, dict] = {
    "spa_vanilla": {
        "app_type": "spa", "secret": False, "port": _PORT,
        "callback": _LOCAL, "logout": _LOCAL, "web_origin": _LOCAL,
        "title": "Vanilla JS SPA (Authorization Code + PKCE)",
    },
    "flask_web": {
        "app_type": "regular_web", "secret": True, "port": _PORT,
        "callback": f"{_LOCAL}/callback", "logout": _LOCAL, "web_origin": _LOCAL,
        "title": "Python Flask (regular web app)",
    },
    "node_express": {
        "app_type": "regular_web", "secret": True, "port": _PORT,
        "callback": f"{_LOCAL}/callback", "logout": _LOCAL, "web_origin": _LOCAL,
        "title": "Node/Express (regular web app)",
    },
    "m2m": {
        "app_type": "non_interactive", "secret": True, "port": _PORT,
        "callback": None, "logout": None, "web_origin": None,
        "title": "Machine-to-Machine (Client Credentials)",
    },
}

_TEXT_SUFFIXES = {".html", ".js", ".py", ".sh", ".md", ".json", ".txt", ".env", ""}


def provision_kwargs(sample_id: str) -> dict:
    """Arguments for provisioning.create_app for this sample."""
    spec = SAMPLE_SPECS[sample_id]
    kw: dict = {"app_type": spec["app_type"]}
    if spec["callback"]:
        kw["callbacks"] = [spec["callback"]]
        kw["logout_urls"] = [spec["logout"]]
        kw["web_origins"] = [spec["web_origin"]]
    return kw


def _slug(text: str) -> str:
    import re
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return s or "app"


def _replacements(sample_id: str, prov: dict) -> dict[str, str]:
    spec = SAMPLE_SPECS[sample_id]
    import json
    return {
        "{{DOMAIN}}": prov["domain"],
        "{{CLIENT_ID}}": prov["client_id"],
        "{{CALLBACK}}": spec["callback"] or "",
        "{{LOGOUT}}": spec["logout"] or "",
        "{{PORT}}": str(spec["port"]),
        "{{AUDIENCE}}": prov.get("audience", ""),
        "{{SCOPES}}": json.dumps(prov.get("scopes", [])),
    }


def generate(sample_id: str, prov: dict, name: str = "") -> dict:
    """Render `sample_id` with the provisioning result `prov` → build dir + zip.

    Returns {"id","dir","zip","files","has_secret"}.
    """
    if sample_id not in SAMPLE_SPECS:
        raise ValueError(f"unknown sample: {sample_id}")
    spec = SAMPLE_SPECS[sample_id]
    src = SAMPLES_DIR / sample_id
    slug = _slug(name or prov.get("name", sample_id))
    out_name = f"{slug}-{sample_id}"
    out_dir = BUILD_DIR / out_name

    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(src, out_dir)

    repl = _replacements(sample_id, prov)
    files = []
    for path in sorted(out_dir.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(out_dir)
        if path.suffix in _TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8")
            for k, v in repl.items():
                text = text.replace(k, v)
            path.write_text(text, encoding="utf-8")
        files.append(str(rel))

    # confidential samples: write the REAL .env (secret out of source)
    if spec["secret"]:
        env_lines = [
            "# Real credentials — DO NOT COMMIT (policy no_secrets_on_client).",
            f"AUTH0_CLIENT_SECRET={prov['client_secret']}",
        ]
        if sample_id == "flask_web":
            env_lines.append(f"APP_SECRET_KEY={secrets.token_hex(32)}")
        elif sample_id == "node_express":
            env_lines.append(f"SESSION_SECRET={secrets.token_hex(32)}")
        (out_dir / ".env").write_text("\n".join(env_lines) + "\n", encoding="utf-8")
        (out_dir / ".gitignore").write_text(".env\n", encoding="utf-8")
        files += [".env", ".gitignore"]

    zip_path = shutil.make_archive(str(BUILD_DIR / out_name), "zip",
                                   root_dir=BUILD_DIR, base_dir=out_name)
    return {
        "id": sample_id,
        "title": spec["title"],
        "dir": str(out_dir),
        "zip": zip_path,
        "files": sorted(files),
        "has_secret": spec["secret"],
    }


if __name__ == "__main__":
    # smoke test with fake provisioning data (no Auth0 call)
    fake = {"domain": "example.us.auth0.com", "client_id": "ABC123",
            "client_secret": "shh", "audience": "https://sso-auth0-demo/api",
            "scopes": ["read:items", "write:items"], "name": "demo"}
    for sid in SAMPLE_SPECS:
        r = generate(sid, fake, "demo")
        print(sid, "->", r["zip"], "| files:", r["files"])
