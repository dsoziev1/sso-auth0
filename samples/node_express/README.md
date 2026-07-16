# Auth0 Express sample (regular web app, Authorization Code)

A Node/Express server-side web app using `express-openid-connect`. This is a
**confidential client**: the client secret is read from `.env`, never in the
source (policy `no_secrets_on_client`). Your real domain and `client_id` are
baked into `server.js`; the secret is in the generated `.env`.

## Run it

```bash
npm install
npm start
```

Open **http://localhost:{{PORT}}**.

1. Click **Log in** → Auth0 Universal Login.
2. First time: click **Sign up**, create an account.
3. Redirected back, your profile is shown → login works. ✅

## Files

- `server.js` — Express + express-openid-connect (`/login`, `/callback`, `/logout` built in).
- `.env` — **your real client secret** + a session secret (generated; gitignored).

## Auth0 settings already applied for you

- Application type: **Regular Web Application** (confidential)
- Allowed Callback URLs: `http://localhost:{{PORT}}/callback`
- Allowed Logout URLs: `http://localhost:{{PORT}}`
- Database connection `sso-auth0-db` enabled (self-service sign-up on)
