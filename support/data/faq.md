# FAQ поддержки — подключение приложений к Auth0 (sso-auth0)

## Почему не работает авторизация: ошибка "Callback URL mismatch"?

Auth0 разрешает редирект только на **точный список** Allowed Callback URLs
приложения (политика `exact_callback_allowlist`). Если после входа появляется
ошибка *callback URL mismatch*, значит `redirect_uri`, который отправляет
приложение, не совпадает буква-в-букву с тем, что прописано в настройках
приложения в Auth0. Частые причины: другой порт (`localhost:3000` vs `:5173`),
`http` вместо `https`, слэш в конце, другой домен.

**Что сделать:** добавьте точный URL приложения в Allowed Callback URLs (для SPA
это адрес самой страницы, напр. `http://localhost:3000`; для regular web —
`http://localhost:3000/callback`). Значение `redirect_uri` в коде должно совпадать
с ним точно. Wildcard-и и открытые редиректы запрещены.

## Как настроить вход для SPA (React/Vue/vanilla)?

SPA — это **public-клиент**: используйте **Authorization Code + PKCE**
(`code_pkce_only`), без client secret (`no_secrets_on_client`). Настройте Allowed
Callback URLs, Allowed Logout URLs и Allowed Web Origins на адрес приложения.
Токены хранит SDK в памяти; Implicit Flow и ROPC запрещены.

## Можно ли отключить MFA — пользователи жалуются?

Нет. MFA обязателен как минимум для администраторов и привилегированных аккаунтов
(`mfa_required`). Отключать нельзя. Чтобы снизить трение — включите **адаптивный
MFA** (по риску): второй фактор запрашивается только в подозрительных входах, а не
всегда. Для обычных пользователей можно смягчить, для админов — всегда on.

## Access token живёт слишком мало, пользователи часто перелогиниваются

Так и задумано: access-токен короткоживущий (≤ 30 минут, `token_ttl_limits`).
Не увеличивайте его срок. Правильное решение — **тихое обновление** через
refresh-токен с ротацией (`getTokenSilently` в SPA SDK): сессия продлевается сама,
без повторного логина. Refresh absolute ≤ 10 ч, idle ≤ 15 мин.

## Ошибка "invalid_client" при получении токена (M2M / client credentials)

`invalid_client` означает, что Auth0 не принял пару client_id/client_secret или
у клиента нет grant на нужный API. Проверьте: (1) client_id и client_secret взяты
из **того же** приложения; (2) секрет не устарел после ротации; (3) у M2M-клиента
есть Client Grant на нужный `audience` с нужными scope; (4) `audience` в запросе
совпадает с identifier API. Секрет — только на сервере, не в клиенте.

## Безопасно ли хранить refresh token в localStorage (SPA)?

Нет. Refresh-токены нельзя хранить в localStorage/sessionStorage или любом
месте, доступном из JavaScript (`no_client_refresh`) — это уязвимо к XSS. Для SPA
используйте Auth0 SDK: access-токен держится в памяти, refresh обновляется с
ротацией; для повышенной безопасности — паттерн BFF (refresh в HttpOnly-cookie на
бэкенде).

## Новый пользователь не может зарегистрироваться / экран входа зациклился

Обычно причина — у приложения **не включён database connection**, либо в нём
выключен self-service sign-up. Universal Login не может создать/пустить
пользователя, если приложение не привязано к connection. Проверьте, что
database-connection включён для этого приложения (enabled clients) и что sign-up
разрешён. Зацикливание также бывает при неверном callback (см. первый вопрос).

## Ошибка CORS при вызове API из браузера

Добавьте адрес SPA в **Allowed Web Origins** приложения в Auth0. Весь трафик —
только HTTPS (`https_only`); для локальной разработки допустим `http://localhost`.

## Как проверить, что токен валиден?

Проверяйте каждый токен: подпись по JWKS Auth0 и поля `iss`, `aud`, `exp`
(`verify_tokens`). Не доверяйте непроверенному токену. Используйте проверенные
библиотеки валидации JWT.
