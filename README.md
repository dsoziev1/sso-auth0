# sso-auth0 — помощник по подключению приложений к Auth0

Базовый проект: веб-приложение, которое помогает подключить приложение к
**Auth0**. Пользователь описывает своё приложение свободным текстом →
получает **безопасный тип регистрации + OAuth-флоу + политики (OWASP/PCI/NIST) +
инструкции**, система **реально создаёт** регистрацию в Auth0-тенанте и отдаёт
**рабочий сэмпл**, который можно запустить и увидеть, что вход работает.

```
описание приложения ─▶ DeepSeek (advisor) ─▶ рекомендация + политики
                    ─▶ Auth0 Management API (реальный провижининг)
                    ─▶ сэмпл.zip с вшитыми client_id/domain ─▶ запуск ─▶ логин работает ✅
```

## Что внутри

- **Advisor на DeepSeek** — интерпретирует описание в `app_type` (spa / native /
  regular_web / non_interactive), флоу и набор политик; ловит запросы, нарушающие
  безопасность.
- **Каталог из 12 политик** подключения, сопоставленных с **OWASP / PCI-DSS /
  NIST** (`policies.py`, [docs/policies-owasp-pci-nist.md](docs/policies-owasp-pci-nist.md)).
- **Реальный провижининг** в Auth0: создаёт client, включает database connection
  для логина, для M2M создаёт demo-API и grant. Идемпотентно, с уборкой.
- **Четыре рабочих сэмпла**: Vanilla JS SPA + PKCE, Python Flask, Node/Express, M2M.
- **Схемы данных и OpenAPI** — `schemas/` (`GET /openapi.yaml`, `GET /policies`).

## Быстрый старт

```bash
cd sso-auth0
cp .env.example .env          # впиши AUTH0_* и DEEPSEEK_API_KEY
pip install -r requirements.txt
bash run.sh                   # http://localhost:8040
```

Открой http://localhost:8040 → опиши приложение → **Analyze** → выбери сэмпл →
**Create & download** → распакуй и запусти (инструкции показываются в UI и в
README сэмпла). Кнопка **Delete this Auth0 app** убирает созданную регистрацию.

## Учётные данные

Берутся из `.env` (см. `.env.example`) **или** из файла `auth0.settings` рядом с
проектом / в `~`:

| Ключ | Назначение |
|---|---|
| `AUTH0_DOMAIN` | домен тенанта, напр. `dev-xxx.us.auth0.com` |
| `AUTH0_CLIENT_ID` / `AUTH0_CLIENT_SECRET` | M2M-приложение с доступом к Management API v2 |
| `DEEPSEEK_API_KEY` | ключ DeepSeek для advisor |

## Безопасность

- **Секреты не в репозитории**: `.env`, `auth0.settings`, `build/` — в `.gitignore`;
  публикуется только `.env.example` с плейсхолдерами.
- **Секреты не в исходниках сэмплов**: SPA/native — public-клиент без секрета
  (PKCE); для confidential-сэмплов секрет пишется только в `.env` внутри архива
  (с предупреждением и своим `.gitignore`).
- Провижининг по умолчанию выбирает безопасные значения (public+PKCE, точный
  allowlist callback, https/localhost) в соответствии с политиками.

## Структура

```
config.py auth0_client.py a0.py   # доступ к Auth0 Management API
llm_client.py advisor.py          # DeepSeek + интерпретация описания
policies.py                       # каталог политик OWASP/PCI/NIST
provisioning.py                   # реальные операции в Auth0 + cleanup
generator.py samples/             # шаблоны сэмплов → zip
web.py run.sh                     # FastAPI-приложение
docs/                             # архитектура, флоу, политики, тестирование, API
schemas/                          # JSON-схемы + openapi.yaml
```

## Документация

- [Архитектура](docs/architecture.md)
- [OAuth-флоу по типам приложений](docs/flows.md)
- [Политики → OWASP / PCI-DSS / NIST](docs/policies-owasp-pci-nist.md)
- [Тестирование](docs/testing.md)
- [HTTP API](docs/api.md)

## Заметки

Проект рассчитан на dev-тенант Auth0 (есть лимит на число приложений/API — чистите
тестовые регистрации кнопкой cleanup). Advisor использует облачный DeepSeek;
локальный офлайн-бэкенд можно добавить по образцу прошлых проектов.
