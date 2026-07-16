# OAuth-флоу по типам приложений

Какой поток аутентификации выбирается для каждого `app_type` и почему (в рамках
политик — см. [policies-owasp-pci-nist.md](policies-owasp-pci-nist.md)).

## SPA (`spa`) и мобильные/десктоп (`native`) — Authorization Code + PKCE

Public-клиенты (нет безопасного места для секрета). Секрета нет вовсе.

```
Пользователь ─▶ App                                Auth0
  клик "Войти"    │  1. redirect /authorize          │
                  │     + code_challenge (PKCE) ─────▶│  Universal Login
                  │                                    │  (форма входа/регистрации, MFA)
                  │  2. redirect обратно с code ◀──────│
                  │  3. POST /oauth/token             │
                  │     code + code_verifier ────────▶│  проверяет PKCE
                  │  4. ◀───── access/id token ────────│
```

- `code_pkce_only`: только Authorization Code + PKCE. Implicit и ROPC запрещены.
- `no_secrets_on_client`: секрета нет — нечего утекать.
- `no_client_refresh`: refresh хранит SDK (in-memory + rotation), не в localStorage.
- `exact_callback_allowlist`: `redirect_uri` в точном allowlist приложения.

## Regular Web (`regular_web`) — Authorization Code (confidential)

Есть бэкенд, который безопасно хранит секрет. Обмен `code`→`token` идёт с бэкенда
с `client_secret`.

```
Браузер ─▶ Backend                                 Auth0
  /login    │  1. redirect /authorize ─────────────▶│  Universal Login
            │  2. redirect /callback?code ◀──────────│
            │  3. POST /oauth/token                 │
            │     code + client_secret ────────────▶│  (секрет с сервера)
            │  4. ◀──── token, ставит сессию ────────│
```

- `no_secrets_on_client`: `client_secret` только на сервере, в `.env` вне репозитория.
- Сессия — в Secure/HttpOnly-cookie (Flask-session / express-openid-connect).

## Machine-to-Machine (`non_interactive`) — Client Credentials

Нет пользователя. Сервис аутентифицируется как он сам и получает токен для API.

```
Service ─▶ Auth0
  POST /oauth/token
    grant_type=client_credentials
    client_id + client_secret + audience ─▶  проверка grant
  ◀──────── access token (scope claim) ────
  вызывает защищённый API с Bearer-токеном
```

- `least_privilege_ttl`: только нужные scope, короткий TTL.
- `verify_tokens`: API проверяет подпись/iss/aud/exp; здесь мы дополнительно
  инспектируем claim `scope` как доказательство прав (см. сэмпл `m2m`).

## Общее для всех

- `https_only`: весь трафик HTTPS; `http://localhost` — только для локальной разработки.
- `mfa_required`: MFA для привилегированных аккаунтов (настраивается в тенанте).
- `token_ttl_limits`: access ≤ 30 мин, refresh absolute ≤ 10 ч, idle ≤ 15 мин.
