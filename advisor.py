#!/usr/bin/env python3
"""LLM advisor: turn a free-text app description into a connection recommendation.

Uses cloud DeepSeek (llm_client) to classify the described application into an
Auth0 app type and matching OAuth flow, select the applicable security policies
from the catalog, and flag anything in the description that would violate a
policy. Output is strict JSON, validated and sanitised against the catalog so
the rest of the app can trust it.

The LLM only *recommends*; the authoritative app_type list and policy ids come
from code (provisioning._APP / policies.POLICIES), so a hallucinated value can
never drive provisioning.
"""

from __future__ import annotations

import json

import policies
from llm_client import LLMClient, LLMError

APP_TYPES = ("spa", "native", "regular_web", "non_interactive")

APP_TYPE_HELP = {
    "spa": "Single-page app running in the browser (React, Vue, Angular, vanilla "
           "JS). Public client, no secret, Authorization Code + PKCE.",
    "native": "Native mobile or desktop app (iOS, Android, Electron). Public "
              "client, Authorization Code + PKCE.",
    "regular_web": "Server-side web app or web app with a backend that can keep a "
                   "secret (Flask, Django, Express, Rails, Spring). Confidential "
                   "client, Authorization Code.",
    "non_interactive": "Machine-to-machine backend / API / cron / daemon with no "
                       "human login. Client Credentials.",
}

# app_type -> (default runnable sample, acceptable alternatives)
SAMPLE_FOR = {
    "spa": ("spa_vanilla", ["spa_vanilla"]),
    "native": ("spa_vanilla", ["spa_vanilla"]),  # browser demo of the PKCE flow
    "regular_web": ("flask_web", ["flask_web", "node_express"]),
    "non_interactive": ("m2m", ["m2m"]),
}

FLOW_FOR = {
    "spa": "Authorization Code + PKCE",
    "native": "Authorization Code + PKCE",
    "regular_web": "Authorization Code (confidential client)",
    "non_interactive": "Client Credentials",
}

# cheap keyword detector for obvious policy-violating asks (belt-and-braces on
# top of the LLM's own warnings)
_VIOLATION_HINTS = {
    "auth0_only": ("firebase", "cognito", "keycloak", "supabase", "passport",
                   "own login", "custom login", "home-grown", "самописн", "свой логин"),
    "code_pkce_only": ("implicit flow", "password grant", "ropc", "resource owner"),
    "no_secrets_on_client": ("secret in the app", "embed the secret", "secret in bundle",
                             "hardcode secret", "секрет в", "зашить секрет"),
    "no_client_refresh": ("refresh in localstorage", "refresh token in localstorage",
                          "store refresh in local", "refresh в localstorage"),
    "https_only": ("http in prod", "plain http", "disable https", "без https"),
    "mfa_required": ("disable mfa", "turn off mfa", "no mfa", "без mfa", "отключить mfa"),
    "token_ttl_limits": ("token for a year", "long-lived token", "never expire",
                         "1 year token", "вечный токен"),
}

_SYSTEM = (
    "You are an Auth0 integration advisor. Given a free-text description of an "
    "application, decide how it should connect to Auth0. Be precise and secure.\n\n"
    "APP TYPES (choose exactly one for `app_type`):\n"
    + "\n".join(f"- {k}: {v}" for k, v in APP_TYPE_HELP.items())
    + "\n\n" + policies.block_text()
    + "\n\nReturn ONLY a JSON object with keys:\n"
    '  "app_type": one of ' + ", ".join(APP_TYPES) + "\n"
    '  "rationale": 1-2 sentences why this app_type fits the description\n'
    '  "policies": array of policy ids (from the list above) that apply to this app\n'
    '  "warnings": array of short strings — anything in the description that would '
    "VIOLATE a policy (name the policy and the safe alternative); [] if none\n"
    '  "summary": one short sentence describing the app, in the user\'s language\n'
    "No markdown, no prose outside the JSON."
)


class Advisor:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient.from_env()

    def advise(self, description: str) -> dict:
        """Return a validated recommendation dict for a free-text description."""
        description = (description or "").strip()
        if not description:
            raise ValueError("description is empty")
        msgs = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": f"Application description:\n{description}"},
        ]
        try:
            res = self._llm.chat(msgs, temperature=0.1, json_mode=True)
            raw = json.loads(res.content)
        except (LLMError, ValueError, json.JSONDecodeError) as e:
            raise AdvisorError(f"advisor failed: {e}") from e
        return self._sanitise(raw, description, res.usage)

    def _sanitise(self, raw: dict, description: str, usage: dict) -> dict:
        app_type = raw.get("app_type")
        if app_type not in APP_TYPES:
            app_type = _fallback_app_type(description)
        valid_ids = set(policies.ids())
        applicable = {p.id for p in policies.for_app_type(app_type)}
        pol = [p for p in (raw.get("policies") or []) if p in valid_ids and p in applicable]
        if not pol:  # never return an empty policy set — fall back to all applicable
            pol = sorted(applicable, key=policies.ids().index)
        warnings = [str(w) for w in (raw.get("warnings") or []) if str(w).strip()]
        warnings += _keyword_warnings(description, [w.lower() for w in warnings])
        default_sample, alternatives = SAMPLE_FOR[app_type]
        return {
            "app_type": app_type,
            "flow": FLOW_FOR[app_type],
            "rationale": str(raw.get("rationale", "")).strip(),
            "summary": str(raw.get("summary", "")).strip(),
            "policies": pol,
            "warnings": warnings,
            "recommended_sample": default_sample,
            "sample_options": alternatives,
            "public_client": app_type in ("spa", "native"),
            "usage": usage,
        }


class AdvisorError(Exception):
    """Advisor could not produce a valid recommendation."""


def _fallback_app_type(description: str) -> str:
    """Deterministic guess if the LLM returns an invalid app_type."""
    d = description.lower()
    if any(k in d for k in ("m2m", "machine", "service-to-service", "cron", "daemon",
                            "backend service", "no user", "no login", "microservice")):
        return "non_interactive"
    if any(k in d for k in ("mobile", "ios", "android", "native", "desktop", "electron")):
        return "native"
    if any(k in d for k in ("spa", "single-page", "single page", "react", "vue",
                            "angular", "browser app")):
        return "spa"
    if any(k in d for k in ("server", "flask", "django", "express", "rails", "spring",
                            "backend", "web app")):
        return "regular_web"
    return "spa"


def _keyword_warnings(description: str, already: list[str]) -> list[str]:
    d = description.lower()
    out = []
    for pid, hints in _VIOLATION_HINTS.items():
        if any(h in d for h in hints):
            pol = policies.by_id(pid)
            msg = f"[{pid}] {pol.title}: {pol.safe_alternative}"
            if not any(pid in a for a in already):
                out.append(msg)
    return out


if __name__ == "__main__":
    import sys
    adv = Advisor()
    desc = " ".join(sys.argv[1:]) or "A React web store where customers log in."
    print(json.dumps(adv.advise(desc), indent=2, ensure_ascii=False))
