#!/usr/bin/env bash
# Launch the sso-auth0 web app.
set -e
cd "$(dirname "$0")"
PORT="${SSO_PORT:-8040}"
echo "sso-auth0 on http://localhost:${PORT}"
exec uvicorn web:app --host 0.0.0.0 --port "${PORT}" "$@"
