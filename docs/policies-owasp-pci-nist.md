# Политики подключения → OWASP / PCI-DSS / NIST

Жёсткие правила безопасного подключения приложений к Auth0. Каждое правило сопоставлено с конкретными контролями международных стандартов, чтобы соответствие было **проверяемым**, а не декларативным. Источник истины — `policies.py` (этот документ генерируется из него); машиночитаемая версия — `GET /policies` и `schemas/policy.schema.json`.

`must` — жёсткий инвариант (нарушать нельзя). `should` — сильный дефолт.

Стандарты: **OWASP** — ASVS 4.0 / Cheat Sheet Series / Top-10; **PCI-DSS** — v4.0 (номера требований); **NIST** — SP 800-63B (Digital Identity), SP 800-63C (Federation), SP 800-53r5 (control ids), SP 800-52r2 (TLS).

## Сводная таблица

| Политика | severity | OWASP | PCI-DSS v4 | NIST |
|---|---|---|---|---|
| **auth0_only** — Authenticate only through Auth0 | must | ASVS V2.1 (Authentication); A07:2021 | 8.3 | SP 800-63B §4, IA-2 |
| **code_pkce_only** — Authorization Code + PKCE (no Implicit / ROPC) | must | ASVS V51 (OAuth/OIDC); OAuth 2.0 Security BCP RFC 9700; OAuth for Native Apps RFC 8252 | 6.2.4 | SP 800-63B §5.1, SP 800-63C |
| **no_secrets_on_client** — Never ship secrets in a client | must | ASVS V6 (Stored Cryptography); ASVS V14.3; A05:2021 | 6.2.4, 8.3.2 | IA-5, SP 800-63B §5.1.1.1 |
| **no_client_refresh** — Refresh tokens never in browser-accessible storage | must | ASVS V3 (Session Management); ASVS V51.4 | 8.3.1 | SP 800-63B §7.1, SC-28 |
| **verify_tokens** — Always verify tokens | must | JWT for Java Cheat Sheet; ASVS V51.3 | 6.2.4 | SC-23, SP 800-63C §6 |
| **https_only** — HTTPS everywhere | must | Transport Layer Security Cheat Sheet; ASVS V9.1 | 4.2.1 | SC-8, SP 800-52r2 |
| **mfa_required** — MFA for privileged accounts | must | ASVS V2.8 (Multi-factor) | 8.4.2, 8.5.1 | SP 800-63B AAL2, IA-2(1) |
| **users_in_auth0** — Users live only in Auth0 | should | ASVS V2.1 | 8.2.1 | IA-4, IA-5 |
| **no_auth_bypass** — No bypass mechanisms | must | A07:2021; ASVS V2.1 | 8.3 | AC-3, IA-2 |
| **least_privilege_ttl** — Least privilege & short-lived access | should | ASVS V51.2; ASVS V8.1 | 7.2.1 | AC-6, SP 800-63B §7.1 |
| **token_ttl_limits** — Hard token lifetime limits | must | Session Management Cheat Sheet; ASVS V3.3 | 8.2.8 | SP 800-63B §4.1.3 / §7.2, AC-12 |
| **exact_callback_allowlist** — Exact callback/redirect allowlist | must | ASVS V51.1; Unvalidated Redirects Cheat Sheet | 6.2.4 | SP 800-63C §6, SI-10 |

## Детали по каждой политике

### [auth0_only] Authenticate only through Auth0  ·  _must_
- **Применимо к:** все типы
- **Правило:** Authentication and user management go through Auth0 only. No parallel identity providers or hand-rolled login (Firebase, Cognito, Keycloak, Supabase, passport.js, custom password checks).
- **Зачем:** A single, hardened identity authority removes weakly-built auth paths and gives one place to enforce MFA, lockout and logging.
- **Безопасная альтернатива:** Add the provider you need as a Social/Enterprise Connection inside Auth0.
- **OWASP:** ASVS V2.1 (Authentication); A07:2021
- **PCI-DSS v4:** 8.3
- **NIST:** SP 800-63B §4, IA-2

### [code_pkce_only] Authorization Code + PKCE (no Implicit / ROPC)  ·  _must_
- **Применимо к:** spa, native, regular_web, non_interactive
- **Правило:** Public clients (SPA, native, mobile) must use Authorization Code Flow with PKCE. Implicit Flow and Resource Owner Password (password grant) are forbidden. M2M uses Client Credentials.
- **Зачем:** Implicit exposes tokens in the URL/history; ROPC hands the app the raw password and defeats MFA and central login. PKCE binds the code to the client that started the flow.
- **Безопасная альтернатива:** Use Authorization Code + PKCE for user login; Client Credentials for service-to-service.
- **OWASP:** ASVS V51 (OAuth/OIDC); OAuth 2.0 Security BCP RFC 9700; OAuth for Native Apps RFC 8252
- **PCI-DSS v4:** 6.2.4
- **NIST:** SP 800-63B §5.1, SP 800-63C

### [no_secrets_on_client] Never ship secrets in a client  ·  _must_
- **Применимо к:** spa, native, regular_web, non_interactive
- **Правило:** Client secrets and private keys never appear in front-end code, a SPA bundle, a mobile binary, or the repository.
- **Зачем:** Anything shipped to a device is extractable; an embedded secret is a public secret and lets anyone impersonate the app.
- **Безопасная альтернатива:** Public clients hold no secret (PKCE). Keep secrets server-side or in a secret manager, in .env outside version control.
- **OWASP:** ASVS V6 (Stored Cryptography); ASVS V14.3; A05:2021
- **PCI-DSS v4:** 6.2.4, 8.3.2
- **NIST:** IA-5, SP 800-63B §5.1.1.1

### [no_client_refresh] Refresh tokens never in browser-accessible storage  ·  _must_
- **Применимо к:** spa, native, regular_web
- **Правило:** Refresh tokens must not live in localStorage, sessionStorage, JS-readable cookies, or the SPA/mobile bundle.
- **Зачем:** XSS or a stolen bundle then yields long-lived access; refresh tokens are high value and must be protected accordingly.
- **Безопасная альтернатива:** Keep refresh on a backend (BFF) or in a Secure/HttpOnly cookie; for a SPA use the Auth0 SDK with rotation and an in-memory access token.
- **OWASP:** ASVS V3 (Session Management); ASVS V51.4
- **PCI-DSS v4:** 8.3.1
- **NIST:** SP 800-63B §7.1, SC-28

### [verify_tokens] Always verify tokens  ·  _must_
- **Применимо к:** все типы
- **Правило:** Every token is verified: signature against the tenant JWKS, plus the iss, aud and exp claims. Never trust an unverified token.
- **Зачем:** Without verification an attacker can forge or replay tokens and bypass authorization entirely.
- **Безопасная альтернатива:** Validate JWTs via Auth0 JWKS (check alg/iss/aud/exp) using a vetted library; reject on any mismatch.
- **OWASP:** JWT for Java Cheat Sheet; ASVS V51.3
- **PCI-DSS v4:** 6.2.4
- **NIST:** SC-23, SP 800-63C §6

### [https_only] HTTPS everywhere  ·  _must_
- **Применимо к:** все типы
- **Правило:** Callback/logout URLs and all traffic use HTTPS. Plain HTTP is only allowed for localhost during development.
- **Зачем:** Tokens and codes over plain HTTP are trivially intercepted; TLS is the baseline for any credential in transit.
- **Безопасная альтернатива:** Use https URLs in every environment; http://localhost only against a dev tenant.
- **OWASP:** Transport Layer Security Cheat Sheet; ASVS V9.1
- **PCI-DSS v4:** 4.2.1
- **NIST:** SC-8, SP 800-52r2

### [mfa_required] MFA for privileged accounts  ·  _must_
- **Применимо к:** все типы
- **Правило:** Multi-factor authentication is mandatory at least for administrators and privileged accounts and must not be disabled.
- **Зачем:** Passwords alone are routinely phished or reused; a second factor is the single highest-impact control against account takeover.
- **Безопасная альтернатива:** Enable Auth0 MFA (Guardian/TOTP/WebAuthn), adaptive by risk; always on for admins.
- **OWASP:** ASVS V2.8 (Multi-factor)
- **PCI-DSS v4:** 8.4.2, 8.5.1
- **NIST:** SP 800-63B AAL2, IA-2(1)

### [users_in_auth0] Users live only in Auth0  ·  _should_
- **Применимо к:** все типы
- **Правило:** Users are created and stored only in Auth0. No local user/password tables shadowing the identity store.
- **Зачем:** A second user store drifts, duplicates password handling, and becomes an un-audited attack surface.
- **Безопасная альтернатива:** Provision users through Auth0 (self-service signup, JIT, SCIM, Management API); link app profiles by Auth0 user_id.
- **OWASP:** ASVS V2.1
- **PCI-DSS v4:** 8.2.1
- **NIST:** IA-4, IA-5

### [no_auth_bypass] No bypass mechanisms  ·  _must_
- **Применимо к:** все типы
- **Правило:** No custom JWTs/sessions, master passwords, backdoors or 'temporary' logins that sidestep Auth0.
- **Зачем:** Every bypass is an unmonitored door that outlives its 'temporary' purpose and defeats all the other controls.
- **Безопасная альтернатива:** Route all access through Auth0 (roles/permissions); for services use an M2M client with least-privilege scopes.
- **OWASP:** A07:2021; ASVS V2.1
- **PCI-DSS v4:** 8.3
- **NIST:** AC-3, IA-2

### [least_privilege_ttl] Least privilege & short-lived access  ·  _should_
- **Применимо к:** все типы
- **Правило:** Request the minimum scopes/permissions and M2M rights; keep access tokens short-lived and enable refresh-token rotation.
- **Зачем:** Narrow, short-lived grants shrink the blast radius of any leaked token.
- **Безопасная альтернатива:** Ask only for needed scopes; short access-token TTL; refresh with rotation and reuse detection.
- **OWASP:** ASVS V51.2; ASVS V8.1
- **PCI-DSS v4:** 7.2.1
- **NIST:** AC-6, SP 800-63B §7.1

### [token_ttl_limits] Hard token lifetime limits  ·  _must_
- **Применимо к:** все типы
- **Правило:** Access token ≤ 30 min; refresh token absolute lifetime ≤ 10 h; refresh inactivity/idle timeout ≤ 15 min (per PCI idle-session limit). Do not exceed these.
- **Зачем:** Bounded lifetimes limit how long a stolen token is useful and force regular re-authentication.
- **Безопасная альтернатива:** Access ≤ 30 min; refresh absolute ≤ 10 h; idle ≤ 15 min; extend sessions via rotating refresh tokens.
- **OWASP:** Session Management Cheat Sheet; ASVS V3.3
- **PCI-DSS v4:** 8.2.8
- **NIST:** SP 800-63B §4.1.3 / §7.2, AC-12

### [exact_callback_allowlist] Exact callback/redirect allowlist  ·  _must_
- **Применимо к:** spa, native, regular_web
- **Правило:** Allowed callback, logout and web-origin URLs are an exact allowlist — no wildcards, no open redirects.
- **Зачем:** Loose redirect matching enables authorization-code theft via attacker-controlled redirect targets.
- **Безопасная альтернатива:** List each exact URL per environment; validate the OAuth state parameter on return.
- **OWASP:** ASVS V51.1; Unvalidated Redirects Cheat Sheet
- **PCI-DSS v4:** 6.2.4
- **NIST:** SP 800-63C §6, SI-10

## Как политики применяются в системе

1. **Advisor** (`advisor.py`) вкладывает список политик в system-промпт (`policies.block_text()`), поэтому LLM не рекомендует нарушения и возвращает предупреждение, если описание приложения им противоречит.
2. **Дешёвый детектор** (`advisor._keyword_warnings`) ловит явные попытки обхода (секрет в бандле, отключить MFA, implicit/ROPC, refresh в localStorage) как страховку поверх LLM.
3. **Провижининг** (`provisioning.py`) физически выбирает безопасные значения: public-клиент без секрета для SPA/native (`no_secrets_on_client`, `code_pkce_only`), точный allowlist callback/logout/web-origin (`exact_callback_allowlist`), только https/localhost (`https_only`).
4. **Сэмплы** не содержат секрет в исходниках — для confidential-клиентов секрет пишется только в `.env` (gitignored) внутри архива.

