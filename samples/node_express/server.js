// Auth0 regular web-app sample (Express + express-openid-connect).
// Confidential client: the client secret is read from the environment (.env),
// NEVER hard-coded here (policy no_secrets_on_client). Domain and client_id
// are baked in below.
require('dotenv').config();
const express = require('express');
const { auth, requiresAuth } = require('express-openid-connect');

const PORT = {{PORT}};
const DOMAIN = '{{DOMAIN}}';
const CLIENT_ID = '{{CLIENT_ID}}';

const app = express();

app.use(
  auth({
    authRequired: false,
    auth0Logout: true,
    baseURL: `http://localhost:${PORT}`,
    clientID: CLIENT_ID,
    issuerBaseURL: `https://${DOMAIN}`,
    secret: process.env.SESSION_SECRET,           // session cookie encryption
    clientSecret: process.env.AUTH0_CLIENT_SECRET, // from .env — never in source
    authorizationParams: { response_type: 'code', scope: 'openid profile email' },
  })
);

app.get('/', (req, res) => {
  if (req.oidc.isAuthenticated()) {
    res.send(
      `<h1>You are logged in ✅</h1>` +
      `<pre>${JSON.stringify(req.oidc.user, null, 2)}</pre>` +
      `<a href="/logout">Log out</a>`
    );
  } else {
    res.send(
      `<h1>Auth0 Express sample</h1>` +
      `<p>Flow: Authorization Code (confidential client).</p>` +
      `<p>First time? Click <b>Sign up</b> on the Auth0 screen.</p>` +
      `<a href="/login">Log in</a>`
    );
  }
});

app.listen(PORT, () =>
  console.log(`Open http://localhost:${PORT} and click "Log in".`)
);
