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

## Откат бота

Бот на сервер пока не выведен: шаги — на случай выкладки на Railway. Подписи — из документации Railway: [Deployment Actions](https://docs.railway.com/deployments/deployment-actions), раздел Rollback.

1. **Код и переменные.** Service → вкладка Deployments → три точки в конце строки прошлого удачного деплоя → Rollback, затем подтвердить откат. Railway вернёт образ Docker и переменные этого деплоя. PostgreSQL — отдельный сервис проекта (шаг 1), откат бота его данные не меняет. У деплоя старше срока хранения по тарифу пункта отката нет — тогда `git revert <коммит>` и push в `main`: Railway задеплоит его сам (шаг 3).
2. **База.** Перенос старых записей о долгах откатывается по метке запуска — [README, «Перенос старых записей — для владельца»](../README.md#перенос-старых-записей--для-владельца), шаг 4.
3. **Проверка.** `curl -i https://ТВОЁ-ПРИЛОЖЕНИЕ.railway.app/health` — ответ 200 и `{"status":"ok","version":"X.Y.Z"}` (`api/main.py`): версия — из файла `VERSION` работающего кода и совпадает с меткой `vX.Y.Z` выпуска, к которому откатились. Код до 0.11.2 версию не отдаёт — для него какой код работает, видно во вкладке Deployments.

## Живая ссылка — GitHub Pages

Живая ссылка — https://zmustafo.github.io/finance-ai-bot-mohirdev/ — прототип экрана «Долги» на вымышленных данных, а не бот. Это сайт проекта на домене github.io, адрес вида `<владелец>.github.io/<репозиторий>`; свой домен не подключён.

**Как опубликована** ([документация](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)). Settings → Pages → Build and deployment → Source: Deploy from a branch; ветка `main`, папка `/docs`. Страница — `docs/index.html`, прототип и снимки — в `docs/design/`. Пустой `docs/.nojekyll` выключает сборку Jekyll: в задаче build запуска «pages build and deployment» — только Checkout и Upload artifact, файлы отдаются как есть. HTTPS ([документация](https://docs.github.com/en/pages/getting-started-with-github-pages/securing-your-github-pages-site-with-https)): сайты на github.io отдаются по HTTPS, «Enforce HTTPS» для домена по умолчанию обязателен — запрос по `http://` перенаправляется на `https://`. Переменных окружения и секретов у страницы нет; у бота они — в `.env.example`.

**Развернуть заново в своём форке.** Pages бесплатен для публичного репозитория. В форке: Settings → Pages → Build and deployment → Source: Deploy from a branch → ветка `main`, папка `/docs` → Save. Сайт откроется по адресу `https://<ваш-логин>.github.io/finance-ai-bot-mohirdev/`, когда закончится первый запуск «pages build and deployment».

**Проверить.** Actions → запуск «pages build and deployment»: задачи build и deploy зелёные. Пока deploy не закончился, адрес отвечает 404 «Site not found» — так и должно быть. Потом все пять адресов отвечают 200:

```bash
SITE=https://zmustafo.github.io/finance-ai-bot-mohirdev
for p in "" design/dolgi-prototype.html design/screens/01-list-dark.png design/screens/04-person-light.png design/screens/10-list-uz-light.png; do
  curl -s -o /dev/null -w "%{http_code} /$p\n" "$SITE/$p"
done
```

**Откат.** Коммит сломал `docs` — `git revert <коммит>` и push в `main`: Pages пересоберёт сайт из `/docs` новым запуском «pages build and deployment». Историю не переписываем; папку `docs` не удаляем — без неё сайт не соберётся.

**Снять сайт** ([документация](https://docs.github.com/en/pages/getting-started-with-github-pages/unpublishing-a-github-pages-site)). На главной странице репозитория, в разделе GitHub Pages, рядом с «Your site is live at» — значок с тремя точками (⋯) → Unpublish site. Настройки и файлы репозитория не меняются; вернуть сайт — проверить источник публикации и сделать коммит в ветку `main`.
