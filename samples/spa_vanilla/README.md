# Auth0 SPA sample (Authorization Code + PKCE)

A single-page app that logs users in with Auth0 Universal Login. This is a
**public client**: there is **no client secret** anywhere (policy
`no_secrets_on_client`). Your real `client_id` and domain are already baked in.

## Run it

```bash
python3 -m http.server {{PORT}}
```

Then open **{{CALLBACK}}** in your browser.

1. Click **Log in** → you are redirected to Auth0 Universal Login.
2. First time: click **Sign up**, create an account, confirm.
3. You are redirected back and your profile appears → login works. ✅

## How it works

- `index.html` loads `auth0-spa-js` and runs the **Authorization Code + PKCE**
  flow. The SDK keeps the access token in memory and manages refresh with
  rotation — nothing sensitive is written to `localStorage`
  (policy `no_client_refresh`).
- The callback / logout URL is the exact URL above — it is on the app's
  allowlist in Auth0 (policy `exact_callback_allowlist`).

## Auth0 settings already applied for you

- Application type: **Single Page Application** (public, token endpoint auth = none)
- Allowed Callback URLs: `{{CALLBACK}}`
- Allowed Logout URLs: `{{LOGOUT}}`
- Allowed Web Origins: `{{CALLBACK}}`
- Database connection `sso-auth0-db` enabled (self-service sign-up on)
