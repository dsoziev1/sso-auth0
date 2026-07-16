#!/usr/bin/env python3
"""Auth0 regular web-app sample (Flask + Authlib, Authorization Code).

Confidential client: the client secret is read from the environment (.env),
NEVER hard-coded here (policy no_secrets_on_client). Your real domain and
client_id are baked in below; the secret lives in the generated .env.
"""
import os
from urllib.parse import quote_plus, urlencode

from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, session, url_for

load_dotenv()

DOMAIN = "{{DOMAIN}}"
CLIENT_ID = "{{CLIENT_ID}}"
PORT = {{PORT}}
CLIENT_SECRET = os.environ["AUTH0_CLIENT_SECRET"]  # from .env — never in source

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET_KEY", "dev-only-change-me")

oauth = OAuth(app)
oauth.register(
    "auth0",
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    client_kwargs={"scope": "openid profile email"},
    server_metadata_url=f"https://{DOMAIN}/.well-known/openid-configuration",
)


@app.route("/")
def home():
    return render_template("home.html", user=session.get("user"))


@app.route("/login")
def login():
    return oauth.auth0.authorize_redirect(
        redirect_uri=url_for("callback", _external=True)
    )


@app.route("/callback")
def callback():
    token = oauth.auth0.authorize_access_token()
    session["user"] = token["userinfo"]
    return redirect("/")


@app.route("/logout")
def logout():
    session.clear()
    params = urlencode(
        {"returnTo": f"http://localhost:{PORT}", "client_id": CLIENT_ID},
        quote_via=quote_plus,
    )
    return redirect(f"https://{DOMAIN}/v2/logout?{params}")


if __name__ == "__main__":
    app.run(host="localhost", port=PORT, debug=True)
