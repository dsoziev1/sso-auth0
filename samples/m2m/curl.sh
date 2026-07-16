#!/usr/bin/env bash
# Fetch an M2M token with curl. The secret is read from .env — not written here.
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a

curl --silent --request POST \
  --url "https://{{DOMAIN}}/oauth/token" \
  --header "content-type: application/json" \
  --data '{
    "grant_type": "client_credentials",
    "client_id": "{{CLIENT_ID}}",
    "client_secret": "'"${AUTH0_CLIENT_SECRET}"'",
    "audience": "{{AUDIENCE}}"
  }'
echo
