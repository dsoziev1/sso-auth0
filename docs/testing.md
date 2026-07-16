# Как протестировать sso-auth0 и убедиться, что логин работает

## 1. Запустить сервис

```bash
cd sso-auth0
pip install -r requirements.txt        # если ещё не стоят
bash run.sh                            # http://localhost:8040
```

Открой http://localhost:8040 — введи описание приложения, нажми **Analyze**,
выбери сэмпл, нажми **Create & download**.

## 2. Проверить каждый сэмпл

Во всех случаях при первом входе на экране Auth0 нажми **Sign up** (самостоятельная
регистрация включена на connection `sso-auth0-db`), затем войди.

### SPA (`spa_vanilla`) — Authorization Code + PKCE, без секрета
```bash
unzip <app>-spa_vanilla.zip && cd <app>-spa_vanilla
python3 -m http.server 3000
# открой http://localhost:3000 → "Log in" → регистрация → профиль показан ✅
```

### Flask (`flask_web`) — regular web, секрет в .env
```bash
unzip <app>-flask_web.zip && cd <app>-flask_web
pip install -r requirements.txt
python3 app.py
# http://localhost:3000 → "Log in" → регистрация → профиль показан ✅
```

### Express (`node_express`) — regular web, секрет в .env
```bash
unzip <app>-node_express.zip && cd <app>-node_express
npm install && npm start
# http://localhost:3000 → "Log in" → профиль показан ✅
```

### M2M (`m2m`) — Client Credentials
```bash
unzip <app>-m2m.zip && cd <app>-m2m
pip install python-dotenv
python3 get_token.py       # печатает реальный access token
python3 verify_scope.py    # декодирует JWT, сверяет scope → MATCH ✅
```

## 3. Проверить провижининг напрямую (без браузера)

```bash
python3 - <<'PY'
import provisioning as P, a0
spa = P.create_app("spa", "check", callbacks=["http://localhost:3000"],
                   logout_urls=["http://localhost:3000"], web_origins=["http://localhost:3000"])
c = a0.client().request("GET", f"/clients/{spa['client_id']}",
        {"fields":"token_endpoint_auth_method,callbacks,grant_types"})
print("public (auth=none):", c["token_endpoint_auth_method"]=="none")
enabled = a0.client().request("GET", f"/connections/{P._load_state()['connection']['id']}/clients")
print("connection enabled for SPA:", spa["client_id"] in [x["client_id"] for x in enabled["clients"]])
print("no secret in SPA result:", "client_secret" not in spa)
P.cleanup()
PY
```

## 4. Валидировать схемы и политики

```bash
python3 - <<'PY'
import json, jsonschema, policies
from pathlib import Path
sch = json.loads(Path("schemas/policy.schema.json").read_text())
for p in policies.as_dicts(): jsonschema.validate(p, sch)
print("all policies valid")
PY
```

## Заметки

- В headless-среде полный браузерный вход проверяется вручную; автоматически
  проверяются корректность вшитых `client_id`/`domain`/`callback`, включённость
  connection и (для M2M) реальный claim `scope`.
- `POST /cleanup {}` удаляет ВСЕ `sso-auth0-*` ресурсы; `{"client_id": "..."}` —
  один. Повторный вызов не падает (идемпотентно).
- Dev-тенант имеет лимит на число приложений/API — чистите тестовые приложения
  через кнопку **Delete this Auth0 app** или `cleanup`.
