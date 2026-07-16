# Auth0 Flask sample (regular web app, Authorization Code)

A server-side web app. This is a **confidential client**: the client secret is
read from `.env` and is **never** in the source (policy `no_secrets_on_client`).
Your real domain and `client_id` are baked into `app.py`; the secret is in the
generated `.env`.

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate      # optional
pip install -r requirements.txt
python3 app.py
```

Open **http://localhost:{{PORT}}**.

1. Click **Log in** → Auth0 Universal Login.
2. First time: click **Sign up**, create an account.
3. Redirected back, your profile is shown → login works. ✅

## Files

- `app.py` — Flask + Authlib; `/login`, `/callback`, `/logout`.
- `.env` — **your real client secret** (generated; gitignored). Keep it secret.
- `templates/home.html` — the page.

## Auth0 settings already applied for you

- Application type: **Regular Web Application** (confidential)
- Allowed Callback URLs: `http://localhost:{{PORT}}/callback`
- Allowed Logout URLs: `http://localhost:{{PORT}}`
- Database connection `sso-auth0-db` enabled (self-service sign-up on)
