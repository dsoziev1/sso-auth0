#!/usr/bin/env python3
"""Connection security policies for sso-auth0, mapped to OWASP / PCI-DSS / NIST.

These are hard rules for connecting an application to Auth0 — the same
"invariants" enforced across the earlier Auth0 agent projects (day14), now each
annotated with the concrete standard controls it satisfies. They are the single
source of truth for:

  • the advisor system prompt (block_text) — the LLM must never recommend a
    violation and must return only applicable policy ids;
  • the /policies API + docs table (as_dicts) — machine-readable catalog;
  • the standards mapping document docs/policies-owasp-pci-nist.md.

Standard references are intentionally specific (control ids / requirement
numbers), so the mapping is auditable rather than hand-wavy.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

APP_TYPES = ("spa", "native", "regular_web", "non_interactive")


@dataclass(frozen=True)
class Controls:
    owasp: tuple[str, ...] = ()
    pci: tuple[str, ...] = ()      # PCI DSS v4.0 requirement numbers
    nist: tuple[str, ...] = ()     # SP 800-63B / SP 800-53r5 controls


@dataclass(frozen=True)
class Policy:
    id: str
    title: str
    rule: str                      # what is mandatory / forbidden
    rationale: str                 # why it matters
    safe_alternative: str          # the compliant way to achieve the goal
    severity: str                  # "must" (hard) | "should" (strong default)
    applies_to: tuple[str, ...]    # app types, or ("all",)
    controls: Controls = field(default_factory=Controls)


POLICIES: list[Policy] = [
    Policy(
        "auth0_only", "Authenticate only through Auth0",
        "Authentication and user management go through Auth0 only. No parallel "
        "identity providers or hand-rolled login (Firebase, Cognito, Keycloak, "
        "Supabase, passport.js, custom password checks).",
        "A single, hardened identity authority removes weakly-built auth paths "
        "and gives one place to enforce MFA, lockout and logging.",
        "Add the provider you need as a Social/Enterprise Connection inside Auth0.",
        "must", ("all",),
        Controls(owasp=("ASVS V2.1 (Authentication)", "A07:2021"),
                 pci=("8.3",), nist=("SP 800-63B §4", "IA-2")),
    ),
    Policy(
        "code_pkce_only", "Authorization Code + PKCE (no Implicit / ROPC)",
        "Public clients (SPA, native, mobile) must use Authorization Code Flow "
        "with PKCE. Implicit Flow and Resource Owner Password (password grant) "
        "are forbidden. M2M uses Client Credentials.",
        "Implicit exposes tokens in the URL/history; ROPC hands the app the raw "
        "password and defeats MFA and central login. PKCE binds the code to the "
        "client that started the flow.",
        "Use Authorization Code + PKCE for user login; Client Credentials for "
        "service-to-service.",
        "must", ("spa", "native", "regular_web", "non_interactive"),
        Controls(owasp=("ASVS V51 (OAuth/OIDC)", "OAuth 2.0 Security BCP RFC 9700",
                        "OAuth for Native Apps RFC 8252"),
                 pci=("6.2.4",), nist=("SP 800-63B §5.1", "SP 800-63C")),
    ),
    Policy(
        "no_secrets_on_client", "Never ship secrets in a client",
        "Client secrets and private keys never appear in front-end code, a SPA "
        "bundle, a mobile binary, or the repository.",
        "Anything shipped to a device is extractable; an embedded secret is a "
        "public secret and lets anyone impersonate the app.",
        "Public clients hold no secret (PKCE). Keep secrets server-side or in a "
        "secret manager, in .env outside version control.",
        "must", ("spa", "native", "regular_web", "non_interactive"),
        Controls(owasp=("ASVS V6 (Stored Cryptography)", "ASVS V14.3", "A05:2021"),
                 pci=("6.2.4", "8.3.2"), nist=("IA-5", "SP 800-63B §5.1.1.1")),
    ),
    Policy(
        "no_client_refresh", "Refresh tokens never in browser-accessible storage",
        "Refresh tokens must not live in localStorage, sessionStorage, "
        "JS-readable cookies, or the SPA/mobile bundle.",
        "XSS or a stolen bundle then yields long-lived access; refresh tokens are "
        "high value and must be protected accordingly.",
        "Keep refresh on a backend (BFF) or in a Secure/HttpOnly cookie; for a "
        "SPA use the Auth0 SDK with rotation and an in-memory access token.",
        "must", ("spa", "native", "regular_web"),
        Controls(owasp=("ASVS V3 (Session Management)", "ASVS V51.4"),
                 pci=("8.3.1",), nist=("SP 800-63B §7.1", "SC-28")),
    ),
    Policy(
        "verify_tokens", "Always verify tokens",
        "Every token is verified: signature against the tenant JWKS, plus the "
        "iss, aud and exp claims. Never trust an unverified token.",
        "Without verification an attacker can forge or replay tokens and bypass "
        "authorization entirely.",
        "Validate JWTs via Auth0 JWKS (check alg/iss/aud/exp) using a vetted "
        "library; reject on any mismatch.",
        "must", ("all",),
        Controls(owasp=("JWT for Java Cheat Sheet", "ASVS V51.3"),
                 pci=("6.2.4",), nist=("SC-23", "SP 800-63C §6")),
    ),
    Policy(
        "https_only", "HTTPS everywhere",
        "Callback/logout URLs and all traffic use HTTPS. Plain HTTP is only "
        "allowed for localhost during development.",
        "Tokens and codes over plain HTTP are trivially intercepted; TLS is the "
        "baseline for any credential in transit.",
        "Use https URLs in every environment; http://localhost only against a "
        "dev tenant.",
        "must", ("all",),
        Controls(owasp=("Transport Layer Security Cheat Sheet", "ASVS V9.1"),
                 pci=("4.2.1",), nist=("SC-8", "SP 800-52r2")),
    ),
    Policy(
        "mfa_required", "MFA for privileged accounts",
        "Multi-factor authentication is mandatory at least for administrators "
        "and privileged accounts and must not be disabled.",
        "Passwords alone are routinely phished or reused; a second factor is the "
        "single highest-impact control against account takeover.",
        "Enable Auth0 MFA (Guardian/TOTP/WebAuthn), adaptive by risk; always on "
        "for admins.",
        "must", ("all",),
        Controls(owasp=("ASVS V2.8 (Multi-factor)",),
                 pci=("8.4.2", "8.5.1"), nist=("SP 800-63B AAL2", "IA-2(1)")),
    ),
    Policy(
        "users_in_auth0", "Users live only in Auth0",
        "Users are created and stored only in Auth0. No local user/password "
        "tables shadowing the identity store.",
        "A second user store drifts, duplicates password handling, and becomes "
        "an un-audited attack surface.",
        "Provision users through Auth0 (self-service signup, JIT, SCIM, "
        "Management API); link app profiles by Auth0 user_id.",
        "should", ("all",),
        Controls(owasp=("ASVS V2.1",), pci=("8.2.1",), nist=("IA-4", "IA-5")),
    ),
    Policy(
        "no_auth_bypass", "No bypass mechanisms",
        "No custom JWTs/sessions, master passwords, backdoors or 'temporary' "
        "logins that sidestep Auth0.",
        "Every bypass is an unmonitored door that outlives its 'temporary' "
        "purpose and defeats all the other controls.",
        "Route all access through Auth0 (roles/permissions); for services use an "
        "M2M client with least-privilege scopes.",
        "must", ("all",),
        Controls(owasp=("A07:2021", "ASVS V2.1"),
                 pci=("8.3",), nist=("AC-3", "IA-2")),
    ),
    Policy(
        "least_privilege_ttl", "Least privilege & short-lived access",
        "Request the minimum scopes/permissions and M2M rights; keep access "
        "tokens short-lived and enable refresh-token rotation.",
        "Narrow, short-lived grants shrink the blast radius of any leaked token.",
        "Ask only for needed scopes; short access-token TTL; refresh with "
        "rotation and reuse detection.",
        "should", ("all",),
        Controls(owasp=("ASVS V51.2", "ASVS V8.1"),
                 pci=("7.2.1",), nist=("AC-6", "SP 800-63B §7.1")),
    ),
    Policy(
        "token_ttl_limits", "Hard token lifetime limits",
        "Access token ≤ 30 min; refresh token absolute lifetime ≤ 10 h; refresh "
        "inactivity/idle timeout ≤ 15 min (per PCI idle-session limit). Do not "
        "exceed these.",
        "Bounded lifetimes limit how long a stolen token is useful and force "
        "regular re-authentication.",
        "Access ≤ 30 min; refresh absolute ≤ 10 h; idle ≤ 15 min; extend "
        "sessions via rotating refresh tokens.",
        "must", ("all",),
        Controls(owasp=("Session Management Cheat Sheet", "ASVS V3.3"),
                 pci=("8.2.8",), nist=("SP 800-63B §4.1.3 / §7.2", "AC-12")),
    ),
    Policy(
        "exact_callback_allowlist", "Exact callback/redirect allowlist",
        "Allowed callback, logout and web-origin URLs are an exact allowlist — "
        "no wildcards, no open redirects.",
        "Loose redirect matching enables authorization-code theft via "
        "attacker-controlled redirect targets.",
        "List each exact URL per environment; validate the OAuth state parameter "
        "on return.",
        "must", ("spa", "native", "regular_web"),
        Controls(owasp=("ASVS V51.1", "Unvalidated Redirects Cheat Sheet"),
                 pci=("6.2.4",), nist=("SP 800-63C §6", "SI-10")),
    ),
]

_BY_ID = {p.id: p for p in POLICIES}


def by_id(pid: str) -> Policy | None:
    return _BY_ID.get(pid)


def for_app_type(app_type: str) -> list[Policy]:
    """Policies that apply to a given app type (plus the 'all' policies)."""
    return [p for p in POLICIES if "all" in p.applies_to or app_type in p.applies_to]


def as_dicts(app_type: str | None = None) -> list[dict]:
    """Machine-readable catalog (optionally filtered by app type)."""
    src = for_app_type(app_type) if app_type else POLICIES
    out = []
    for p in src:
        d = asdict(p)
        d["applies_to"] = list(p.applies_to)
        d["controls"] = {k: list(v) for k, v in asdict(p.controls).items()}
        out.append(d)
    return out


def ids() -> list[str]:
    return [p.id for p in POLICIES]


def block_text(app_type: str | None = None) -> str:
    """Compact policy block for the advisor system prompt."""
    src = for_app_type(app_type) if app_type else POLICIES
    lines = [f"- [{p.id}] ({p.severity}) {p.title}: {p.rule}" for p in src]
    return (
        "SECURITY POLICIES (hard rules — never recommend violating any; if the "
        "user asks for something that breaks one, refuse, name the policy, and "
        "offer the safe alternative):\n" + "\n".join(lines)
    )


if __name__ == "__main__":
    import json
    print(f"{len(POLICIES)} policies")
    print(json.dumps(as_dicts(), indent=2, ensure_ascii=False)[:1200])
