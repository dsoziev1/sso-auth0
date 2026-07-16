# Auth0 M2M sample (Client Credentials)

A backend/service integration: no user login. The app authenticates as itself
and receives an access token for the demo API `{{AUDIENCE}}` with scopes
`{{SCOPES}}`. The client secret is read from `.env`, never hard-coded (policy
`no_secrets_on_client`).

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate     # optional
pip install python-dotenv
python3 get_token.py      # prints a real access token
python3 verify_scope.py   # decodes the JWT and checks the scope claim → MATCH ✅
```

Or with curl:

```bash
bash curl.sh
```

## What it proves

`verify_scope.py` fetches a token and reads the **`scope` claim from the JWT
itself** (not from config), confirming the credentials really grant
`{{SCOPES}}`. That is the M2M analog of "login works".

## Auth0 settings already applied for you

- Application type: **Machine to Machine** (confidential)
- Authorized for API `sso-auth0-demo-api` (`{{AUDIENCE}}`)
- Granted scopes: `{{SCOPES}}`
