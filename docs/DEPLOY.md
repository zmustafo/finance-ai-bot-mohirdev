# 🚀 Деплой на Railway — пошаговая инструкция

## Шаг 1: База данных

В проекте Railway добавь PostgreSQL. Строку подключения возьми из его переменных и замени начало
`postgresql://` на `postgresql+asyncpg://`: бот работает через асинхронный драйвер и берёт адрес как есть.
Таблицы бот создаёт сам при первом запуске.

## Шаг 2: Переменные окружения

Railway → твой проект → сервис бота → Variables. Полный список с пояснениями — в `.env.example`,
источник правды — `config/settings.py`.

Обязательные:

```
BOT_TOKEN=токен_от_BotFather
ANTHROPIC_API_KEY=ключ_Anthropic_API
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname
WEBHOOK_URL=https://ТВОЁ-ПРИЛОЖЕНИЕ.railway.app
WEBHOOK_SECRET=сгенерируй_случайную_строку   # 1–256 знаков: A-Z, a-z, 0-9, _ и -
DB_ENCRYPTION_KEY=сгенерируй_ключ
MINI_APP_URL=https://ТВОЁ-ПРИЛОЖЕНИЕ.railway.app
DEBUG=false
```

По желанию:

```
YANDEX_STT_API_KEY=ключ_Yandex_SpeechKit   # голосовой ввод; пусто — голос выключен
ADMIN_USERNAME=свой_логин                   # админ-панель; без ADMIN_PASSWORD она выключена
ADMIN_PASSWORD=длинный_пароль
ADMIN_JWT_SECRET=случайная_строка
ADMIN_SLUG=случайный_slug                    # адрес панели: /admin-<ADMIN_SLUG>
ADMIN_ALLOWED_IPS=                           # белый список IP через запятую
```

`PORT` Railway задаёт сам, `APP_PORT` не нужен.

Приложение работает за прокси Railway. Задай `FORWARDED_ALLOW_IPS` — адреса или сеть, с которых прокси подключается к приложению, через запятую: тогда лимит запросов, блокировки и список адресов админ-панели видят адрес пользователя, который прокси добавил в `X-Forwarded-For`. `*` и `0.0.0.0/0` не ставь: тогда адрес задаёт сам клиент. Без настройки все пользователи получат адрес прокси — общий лимит запросов и общую блокировку, вместе с вебхуком; при запуске сервер предупредит об этом в журнале. Railway не публикует адреса своего прокси, поэтому значение для Railway разработчик выбирает до развёртывания — вопрос 37 в `docs/OPEN_QUESTIONS.md`.

### Генерация ключей (запусти локально):
```bash
# DB_ENCRYPTION_KEY:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# WEBHOOK_SECRET и ADMIN_JWT_SECRET:
python -c "import secrets; print(secrets.token_urlsafe(32))"

# ADMIN_SLUG:
python -c "import secrets; print(secrets.token_urlsafe(12))"
```

`DB_ENCRYPTION_KEY` сохрани и вне Railway: без него старые сообщения в базе не прочитать.

## Шаг 3: Сборка и деплой

Railway → New Project → Deploy from GitHub repo → свой репозиторий. Дальше Railway деплоит каждый push в `main`.
Без GitHub — из корня проекта через Railway CLI:

```bash
railway up
```

Сборку задаёт `railway.toml`: зависимости Python, затем `npm ci && npm run build` в `mini_app/`.
Готовый `mini_app/dist/` FastAPI отдаёт как статику, отдельно собирать Mini App не нужно.

## Шаг 4: Вебхук

Если `WEBHOOK_URL` задан, бот при старте сам ставит вебхук на `WEBHOOK_URL/webhook` и передаёт Telegram `WEBHOOK_SECRET`:
Telegram присылает секрет в заголовке `X-Telegram-Bot-Api-Secret-Token` каждого запроса, а сервер без верного заголовка запрос не принимает.
Без `WEBHOOK_SECRET` режим вебхука не запускается. Вручную ничего настраивать не нужно: при запуске новой версии и после смены секрета
бот сам переставит вебхук. Без `WEBHOOK_URL` бот работает в режиме polling — так удобно локально.

## ✅ Чеклист перед деплоем

- [ ] PostgreSQL добавлен, `DATABASE_URL` начинается с `postgresql+asyncpg://`
- [ ] Заданы обязательные переменные из шага 2
- [ ] `WEBHOOK_SECRET` — 1–256 знаков, только `A-Z`, `a-z`, `0-9`, `_` и `-`
- [ ] `FORWARDED_ALLOW_IPS` — адреса или сеть прокси платформы, не `*` (для Railway — вопрос 37)
- [ ] `DEBUG=false`
- [ ] `DB_ENCRYPTION_KEY` сохранён вне Railway
- [ ] Для голоса задан `YANDEX_STT_API_KEY`
- [ ] Для админ-панели заданы `ADMIN_PASSWORD`, `ADMIN_JWT_SECRET`, `ADMIN_SLUG` и свой `ADMIN_USERNAME`
- [ ] `MINI_APP_URL` указывает на адрес приложения в Railway
- [ ] Для версии с пилотом «Долги»: старые записи перенесены до её запуска — копия базы → пробный прогон → `--apply` ([README](../README.md#перенос-старых-записей--для-владельца))
