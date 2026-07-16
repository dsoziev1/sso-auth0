#!/usr/bin/env python3
"""Auth0 Management API credentials for sso-auth0.

Credentials are resolved by priority:
  1. Environment variables (.env next to the project):
       AUTH0_DOMAIN, AUTH0_CLIENT_ID, AUTH0_CLIENT_SECRET
  2. An `auth0.settings` file (the format the user provided):
       clientid: ...
       secret: ...
       auth0 domain: ...
     Location: env var AUTH0_SETTINGS, or ./auth0.settings, or ~/auth0.settings.

The Management API audience is derived from the domain: https://<domain>/api/v2/.

Secrets never enter the repository: .env and auth0.settings are gitignored;
only .env.example (placeholders) is published.

Ported from deepseek-cli-day20/config.py (unchanged behaviour).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv optional but recommended
    def load_dotenv(*_a, **_k):  # type: ignore
        return False


# Load .env next to this file so the app works from any cwd.
_HERE = Path(__file__).resolve().parent
load_dotenv(_HERE / ".env")


class ConfigError(Exception):
    """Auth0 credentials could not be assembled (no .env and no settings)."""


@dataclass
class Auth0Config:
    domain: str
    client_id: str
    client_secret: str

    @property
    def audience(self) -> str:
        return f"https://{self.domain}/api/v2/"

    @property
    def token_url(self) -> str:
        return f"https://{self.domain}/oauth/token"

    @property
    def api_base(self) -> str:
        return f"https://{self.domain}/api/v2"

    @property
    def issuer(self) -> str:
        return f"https://{self.domain}/"


def _parse_settings_file(path: Path) -> dict[str, str]:
    """Parse an auth0.settings file into {client_id, client_secret, domain}."""
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("http") or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip().lower()
        val = val.strip()
        if not val:
            continue
        if key == "clientid":
            out["client_id"] = val
        elif key == "secret":
            out["client_secret"] = val
        elif key in ("auth0 domain", "domain"):
            out["domain"] = val
    return out


def _settings_candidates() -> list[Path]:
    cands: list[Path] = []
    env_path = os.environ.get("AUTH0_SETTINGS")
    if env_path:
        cands.append(Path(env_path).expanduser())
    cands.append(_HERE / "auth0.settings")
    cands.append(Path.home() / "auth0.settings")
    return cands


def load_config() -> Auth0Config:
    """Assemble Auth0Config from env or an auth0.settings file. Raises ConfigError."""
    domain = os.environ.get("AUTH0_DOMAIN", "").strip()
    client_id = os.environ.get("AUTH0_CLIENT_ID", "").strip()
    client_secret = os.environ.get("AUTH0_CLIENT_SECRET", "").strip()

    if not (domain and client_id and client_secret):
        for path in _settings_candidates():
            if path.is_file():
                data = _parse_settings_file(path)
                domain = domain or data.get("domain", "")
                client_id = client_id or data.get("client_id", "")
                client_secret = client_secret or data.get("client_secret", "")
                if domain and client_id and client_secret:
                    break

    if not (domain and client_id and client_secret):
        raise ConfigError(
            "No Auth0 credentials. Set AUTH0_DOMAIN / AUTH0_CLIENT_ID / "
            "AUTH0_CLIENT_SECRET in .env (see .env.example) or place an "
            "auth0.settings file next to the project."
        )

    # normalize domain (strip scheme / trailing slash if pasted from a URL)
    domain = domain.replace("https://", "").replace("http://", "").rstrip("/")
    return Auth0Config(domain=domain, client_id=client_id, client_secret=client_secret)
