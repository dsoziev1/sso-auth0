# HTTP API sso-auth0

Полное машиночитаемое описание — [`schemas/openapi.yaml`](../schemas/openapi.yaml)
(также отдаётся по `GET /openapi.yaml`). Схемы тел — в `schemas/*.json`.

Базовый адрес по умолчанию: `http://localhost:8040`.

## POST /advise
Рекомендация по описанию приложения.

Запрос (`app_request.schema.json`):
```json
{ "description": "React web store where customers log in" }
```
Ответ (`advice.schema.json`, сокращённо):
```json
{
  "app_type": "spa",
  "flow": "Authorization Code + PKCE",
  "summary": "...", "rationale": "...",
  "policies": ["auth0_only", "code_pkce_only", "..."],
  "policy_details": [ { "id": "code_pkce_only", "title": "...", "controls": {"owasp": [...], "pci": [...], "nist": [...]} } ],
  "warnings": [],
  "recommended_sample": "spa_vanilla",
  "sample_options": ["spa_vanilla"],
  "public_client": true
}
```

## POST /provision  ·  POST /provision_stream
Создать реальную регистрацию в Auth0 и сгенерировать сэмпл.

Запрос:
```json
{ "sample_id": "spa_vanilla", "name": "my-shop" }
```
`/provision` возвращает `provision_result.schema.json`. `/provision_stream` шлёт
Server-Sent Events (`data: {"step":...,"msg":...}`), финальное событие — `step:"done"`
с полем `result` того же формата.

Ответ (сокращённо):
```json
{
  "client_id": "abc...", "app_type": "spa", "domain": "dev-xxx.us.auth0.com",
  "sample_id": "spa_vanilla", "download_id": "6618ef7a870f",
  "download_url": "/download/6618ef7a870f",
  "has_secret": false, "files": ["index.html","README.md","run.sh"],
  "run_steps": ["...", "..."], "audience": null, "scopes": null
}
```

## GET /download/{id}
Отдаёт сгенерированный `sample.zip` (`application/zip`). `id` — из `download_url`.

## POST /cleanup
Удаляет провижининг.
```json
{ "client_id": "abc..." }   // один app; {} — ВСЕ sso-auth0-* ресурсы
```
Ответ: `{ "deleted_clients": [...], "deleted_connection": ..., "deleted_api": ... }`.

## GET /policies
Полный каталог политик (массив `policy.schema.json`).

## GET /openapi.yaml · GET /health
OpenAPI-спека и liveness-проба (`{"ok": true}`).
