# Запуск GymFrog

[Инструкция на английском](self-hosting.md) · [Код бота](../app/worker.py) · [Миниаппка](../frontend/src/main.tsx)

## Попробовать в браузере

Из корня репозитория запусти Docker Compose v2.

```sh
docker compose -f compose.app.yaml build api
docker compose -f compose.app.yaml up -d --wait
```

Открой [миниаппку](http://127.0.0.1:8128/fitness/app/). Заполни анкету вымышленными данными, выбери тренировку и начни подход. В режиме предпросмотра используется один общий тестовый профиль. Доступ к нему оставь на локальном компьютере. Перед запуском своего бота освободи порт командой `docker compose -f compose.app.yaml down`.

## Подключить Telegram

1. Создай своего бота через [BotFather](https://t.me/BotFather). Скопируй [шаблон](../deploy/telegram.env.example) в файл `.env.telegram` в корне репозитория. Доступ к файлу нужен только владельцу.
2. Укажи токен в `FITNESS_BOT_TOKEN`, свой числовой Telegram ID в `FITNESS_ALLOWED_USERS` и публичный адрес вида `https://example.org/fitness/app/` в `FITNESS_APP_URL`. Дополнительные ID перечисляй через запятую.
3. Дважды выполни `python -c "import secrets; print(secrets.token_hex(32))"`. Одно значение запиши в `POSTGRES_PASSWORD`, второе в `FITNESS_WEBHOOK_SECRET`.
4. Запусти сервер, базу и обработчик Telegram.

```sh
docker compose --env-file .env.telegram -f compose.telegram.yaml build api
docker compose --env-file .env.telegram -f compose.telegram.yaml up -d --wait
```

Настрой домен, сертификат HTTPS и [маршруты Nginx](../deploy/nginx.conf.example). Через публичный адрес должны работать миниаппка, API и webhook. Проверь, что `/fitness/api/v1/config` возвращает `{"preview":false}`. Затем зарегистрируй команды и webhook своего бота.

```sh
docker compose --env-file .env.telegram -f compose.telegram.yaml exec -T api python -m app.register
```

Открой приватный чат, отправь `/start`, заполни анкету и запусти тренировку. Команда `/app` открывает миниаппку с тем же профилем. Смена веса перед следующим подходом доступна в обоих интерфейсах. Команды `/stats` и `/language` открывают статистику и выбор языка.

Для предпросмотра и бота создаются разные тома PostgreSQL. Перед обновлением сохрани резервную копию базы. Миграции применяются при запуске. [Проверки и диагностика](self-hosting.md#verify-a-deployment).
