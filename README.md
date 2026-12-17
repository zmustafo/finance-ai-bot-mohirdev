<h1 align="center">Finance AI Bot</h1>

<p align="center">
  Telegram-бот для учёта личных финансов: траты, доходы и долги — текстом или голосом, на русском или узбекском.<br>
  <sub>Версия 0.9.0 · Telegram-бот и Mini App · Python (aiogram, FastAPI) · React · PostgreSQL · Claude API</sub>
</p>

<p align="center"><a href="#пилот-долги"><b>Пилот «Долги»</b></a> · <a href="#часть-2-для-инженеров">Для инженеров</a> · <a href="docs/PRD.md">PRD</a></p>

---

**Оглавление**

- [Часть 1: продукт](#часть-1-продукт)
  - [Деньги и долги без таблиц](#деньги-и-долги-без-таблиц)
  - [Что умеет бот](#что-умеет-бот)
  - [Пилот «Долги»](#пилот-долги)
- [Часть 2: для инженеров](#часть-2-для-инженеров)
  - [Как устроено](#как-устроено)
  - [Запуск на своём компьютере](#запуск-на-своём-компьютере)
  - [Тесты](#тесты)
  - [Деплой](#деплой)
  - [Документы](#документы)
- [Лицензия](#лицензия)

---

# Часть 1: продукт

## Деньги и долги без таблиц

Учёт денег часто бросают: записывать каждую трату в таблицу долго. Долги между знакомыми — кто кому сколько должен и когда вернёт — держат в голове или в заметках.

Finance AI Bot принимает трату, доход или долг обычным сообщением — текстом или голосом. ИИ разбирает сообщение, ставит категорию и показывает карточку. В базу запись попадает только после «✅ Записать». В Mini App внутри Telegram — главная с балансом месяца, операции, долги, кредиты и ИИ-чат.

## Что умеет бот

Скриншотов приложения пока нет: их снимут на вымышленных данных в этапе 4 пилота ([docs/STAGES.md](docs/STAGES.md)).

<details>
<summary><b>Возможности версии 0.9.0 — где они в коде</b></summary>

| Что | Где в коде |
|---|---|
| Трата, доход или долг текстом и голосом на русском или узбекском; карточка «✅ Записать / ✏️ Изменить / ❌ Отмена» | `core/ai/parser.py`, `bot/handlers/voice.py`, `bot/keyboards/confirm.py` |
| Чек по фото: ИИ читает его в тот же формат, что и текст | `core/ai/vision.py` |
| Mini App: главная (баланс месяца, доходы и расходы, статистика за 6 месяцев, долги, кредиты), мониторинг операций, долги, кредиты, ИИ-чат; ещё вклады, цели, бюджеты, сохранённые платежи, настройки | `mini_app/src/pages/` |
| Отчёты в Excel: операции, долги по человеку, кредиты | `api/routers/reports.py`, `core/excel/generator.py` |
| ИИ-сводка в 09:00 и наглядный отчёт в 22:00 по Ташкенту; отчёт дня в 22:00 — у тех, кто его включил | `bot/schedulers/daily_pulse.py`, `bot/schedulers/daily_report.py` |
| Предупреждение, когда расход по категории дошёл до 80 % бюджета | `bot/schedulers/budget_alerts.py` |
| Напоминание о сохранённом платеже за 1–3 дня до срока | `bot/schedulers/payment_reminders.py` |
| Админ-панель владельца: без пароля выключена, свой адрес, доступ можно ограничить списком IP | `api/routers/admin.py`, `admin/` |
| Тексты сообщений бота и ИИ-чата хранятся в базе зашифрованными | `core/security/field_cipher.py` |

</details>

## Пилот «Долги»

Сейчас идёт пилот: раздел «Долги» переделывается так, чтобы у долга была одна правда. Долг, записанный в боте, голосом или в Mini App, должен быть виден везде с одним итогом по каждой валюте.

- **Сейчас** — план готов: требования, архитектура, этапы и прототип экрана; кода пилота ещё нет — этап 1а ждёт «да» на установку пакетов и PostgreSQL. Цель — [docs/PRD.md](docs/PRD.md), раздел 2; этапы и сроки — [docs/STAGES.md](docs/STAGES.md).
- **Что не так в версии 0.9.0** — по коду ошибки в 4 из 5 тестовых сценариев, новый долг в Mini App — 9 шагов; приложение для подсчёта не запускали, подтвердит автотест ([docs/PRD.md](docs/PRD.md), раздел 2).
- **Прототип экрана** — [docs/design/dolgi-prototype.html](docs/design/dolgi-prototype.html), описание — [docs/design/README.md](docs/design/README.md). Это кликабельный прототип на вымышленных данных, а не экран приложения: скачайте файл и откройте его в браузере.

---

# Часть 2: для инженеров

## Как устроено

- **Бот** (`bot/`): aiogram 3.15 — сообщения, голос, карточки подтверждения, планировщики.
- **API** (`api/`): FastAPI 0.115 — данные для Mini App, вход по подписи Telegram initData (`api/deps.py`); раздаёт собранный Mini App.
- **Mini App** (`mini_app/`): React 19, Vite 8, Tailwind 4; тексты на русском и узбекском (`mini_app/src/i18n.ts`).
- **ИИ** (`core/ai/`): Claude Haiku 4.5 — разбор текста и фото, ИИ-чат, сводки; голос в текст — Yandex SpeechKit.
- **База** (`db/`): PostgreSQL 16, SQLAlchemy 2.0 и asyncpg.
- **Запуск** (`main.py`): бот и API работают в одном процессе.

Схемы компонентов, данных и потоков — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Запуск на своём компьютере

Нужны: токен бота от @BotFather, ключи Claude API и Yandex SpeechKit. Значения вписываются в `.env` по комментариям в `.env.example`. `.env` в git не попадает.

<details>
<summary><b>Через Docker Compose — база и приложение</b></summary>

```bash
git clone <адрес этого репозитория>
cd finance-ai-bot-mohirdev
cp .env.example .env    # заполните значения по комментариям
# в DATABASE_URL замените localhost на postgres — приложение работает внутри compose
docker compose up --build
```

</details>

<details>
<summary><b>Без Docker для приложения — Python и Node на своей машине</b></summary>

Нужны Python 3.12, как в `Dockerfile`, и Node.js 20.19+ или 22.12+ — этого требует Vite 8.

```bash
cp .env.example .env    # заполните значения по комментариям
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd mini_app && npm ci && npm run build && cd ..
docker compose up -d postgres      # или своя PostgreSQL 16 — адрес в DATABASE_URL
python main.py
```

Пустой `WEBHOOK_URL` — бот получает сообщения через polling, API — на порту `APP_PORT` (8000). `DEBUG=false` не меняйте: при `true` сервер принимает запросы без подписи Telegram (`.env.example`).

</details>

## Тесты

В версии 0.9.0 тестов нет. Они появятся в этапе 1а пилота: pytest на PostgreSQL 16 ([docs/STAGES.md](docs/STAGES.md)).

## Деплой

[docs/DEPLOY.md](docs/DEPLOY.md) — инструкция деплоя на Railway из базы v0.9.0; шагов отката в ней пока нет. На интенсиве бот на сервер не выводим ([решение](docs/decisions.md#2026-12-17--бота-на-сервер-на-интенсиве-не-выводим)).

## Документы

[PRD](docs/PRD.md) · [Архитектура](docs/ARCHITECTURE.md) · [Этапы](docs/STAGES.md) · [Решения](docs/decisions.md) · [Открытые вопросы](docs/OPEN_QUESTIONS.md) · [Исследование](docs/RESEARCH.md) · [Прототип «Долгов»](docs/design/README.md) · [Изменения](CHANGELOG.md)

## Лицензия

Код — под [GNU AGPL-3.0](LICENSE).

<sub>Сделано по шаблону Mohirdev end-to-end, см. [guide/README.md](guide/README.md).</sub>
