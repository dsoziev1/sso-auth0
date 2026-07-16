# Архитектура sso-auth0

Помощник по подключению приложений к Auth0. Пользователь описывает приложение
свободным текстом → система рекомендует безопасный тип регистрации и OAuth-флоу,
показывает применимые политики (OWASP/PCI/NIST), **реально создаёт** регистрацию
в Auth0-тенанте и отдаёт **рабочий сэмпл**, который запускается и логинится.

## Поток данных

```
                         ┌────────────────────────────────────────────┐
   браузер (UI)          │                 web.py (FastAPI)           │
   ─ описание app ──────▶│  POST /advise         ─▶ advisor.py ─▶ DeepSeek (LLM)
                         │                          │  policies.py (каталог правил)
   ◀─ рекомендация ──────│                          ▼
      + политики         │  POST /provision_stream ─▶ provisioning.py ─▶ Auth0 Mgmt API
                         │        (SSE-трейс)         │  (создать client, connection, API+grant)
   ─ выбор сэмпла ──────▶│                            ▼
                         │                          generator.py ─▶ build/<app>.zip
   ◀─ zip + инструкции ──│  GET  /download/{id}       (шаблоны samples/*, вшитые creds)
                         │  POST /cleanup          ─▶ provisioning.cleanup()
                         └────────────────────────────────────────────┘
```

## Слои

| Модуль | Ответственность |
|---|---|
| `config.py` | Учётные данные Auth0 из `.env` или `auth0.settings`; `Auth0Config`. |
| `auth0_client.py` | Транспорт к Management API v2: M2M-токен, retry 429, маскирование секретов в логах. |
| `a0.py` | Тонкий фасад: ленивые синглтоны client/cfg, резолверы, декод JWT. |
| `llm_client.py` | Облачный DeepSeek (OpenAI-совместимый), строгий JSON-режим. |
| `policies.py` | Каталог из 12 политик безопасности + маппинг на OWASP/PCI/NIST. Источник истины. |
| `advisor.py` | LLM: свободный текст → `{app_type, flow, policies, warnings}` (валидируется по каталогу). |
| `provisioning.py` | Реальные операции в Auth0: создать client/connection/API+grant, идемпотентно, cleanup. |
| `generator.py` | Рендер шаблона сэмпла реальными creds → zip. Секреты только в `.env` архива. |
| `web.py` | FastAPI: UI + эндпоинты (advise/provision/download/cleanup/policies). |
| `samples/` | Шаблоны сэмплов (SPA / Flask / Express / M2M) с плейсхолдерами `{{...}}`. |

## Ключевые архитектурные решения

- **LLM только рекомендует.** Авторитетный список `app_type` и id политик — в коде
  (`provisioning._APP`, `policies.POLICIES`). Галлюцинация LLM не может управлять
  провижинингом: `advisor._sanitise` отбрасывает неизвестные значения.
- **Реальный провижининг, безопасный по умолчанию.** SPA/native → public-клиент
  без секрета (PKCE); confidential-клиенты отдают секрет только в `.env` архива,
  никогда в исходники.
- **Connection-клиенты через новый эндпоинт.** Этот тенант управляет связкой
  connection↔client через `PATCH /connections/{id}/clients` (массив
  `{client_id,status}`), а не через устаревшее поле `enabled_clients`. Состояние
  провижининга кэшируется в `.sso_state.json`, т.к. Management API не возвращает
  список включённых клиентов на чтении.
- **Идемпотентность и уборка.** Все ресурсы префиксуются `sso-auth0-*`; повторный
  провижининг переиспользует по имени; `cleanup()` удаляет по префиксу.

## Окружение

- Auth0 dev-тенант (M2M-приложение с доступом к Management API v2).
- DeepSeek (облако) для advisor. Ключи — в `.env` (см. `.env.example`), не в репозитории.
- Зависимости: `fastapi`, `uvicorn`, `httpx`, `python-dotenv`, `jsonschema`, `PyYAML`.
