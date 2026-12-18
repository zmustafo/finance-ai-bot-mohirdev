<h1 align="center">Finance AI Bot</h1>

<p align="center">
  Telegram-бот для учёта личных финансов: траты, доходы и долги — текстом или голосом, на русском или узбекском.<br>
  <sub>Версия 0.11.7 · Telegram-бот и Mini App · Python (aiogram, FastAPI) · React · PostgreSQL · Claude API</sub>
</p>

<p align="center"><a href="https://zmustafo.github.io/finance-ai-bot-mohirdev/"><b>Живая ссылка: прототип «Долгов»</b></a> · <a href="#пилот-долги">Пилот «Долги»</a> · <a href="#часть-2-для-инженеров">Для инженеров</a> · <a href="docs/PRD.md">PRD</a></p>

**Qisqacha (o'zbekcha)**

- **Bu nima:** shaxsiy moliya uchun Telegram-bot — xarajat, daromad va qarzlarni matn yoki ovoz bilan, rus yoki o'zbek tilida yozadi; Telegram ichida Mini App bor.
- **Intensivgacha:** 0.9.0 versiyasi — bot, API, Mini App va admin panel tayyor edi.
- **Intensivda qilindi:** «Qarzlar» bo'limi rejasi (talablar, arxitektura, bosqichlar) va ekran prototipi; 0, 1a va 1b bosqichlar — 0.9.0 kodidagi beshta zaif joy test va tuzatish bilan yopildi, qarzlar xizmati va eski yozuvlarni ko'chirish skripti testlar bilan yozildi; demo-ma'lumotlar, jonli havola va AI bilan ish jurnali.
- **Hali qilinmagan:** qarzlar xizmati bot, API va Mini Appga ulanmagan; yangi ekran hozircha faqat prototip; bot serverga chiqarilmagan; 2–4 bosqichlar — navbatdagi ish, topshirishdan oldin.
- **Qayerga qarash:** [jonli havola](https://zmustafo.github.io/finance-ai-bot-mohirdev/), [PRD](docs/PRD.md), [qarorlar](docs/decisions.md), [ai-log](ai-log/).
- **Til:** loyiha dasturchining iltimosi bilan rus tilida yuritiladi, intensiv tashkilotchilari ruxsat bergan — [docs/decisions.md](docs/decisions.md#2026-12-17--язык-проекта--русский), «Язык проекта — русский» yozuvi.

## Для проверяющего: с чего начать

- **Живая ссылка** — [прототип экрана «Долги»](https://zmustafo.github.io/finance-ai-bot-mohirdev/) и снимки настоящего Mini App, данные вымышленные; GitHub Pages; это не работающий бот.
- **Снимки приложения** — [три экрана настоящего Mini App](#что-умеет-бот) на демо-данных, вымышленных: сняты на своём компьютере со своей базой; открыть самому — [«Демо-данные»](#демо-данные).
- **Требования** — [docs/PRD.md](docs/PRD.md): что меняет пилот «Долги» и зачем.
- **Решения** — [docs/decisions.md](docs/decisions.md): 92 записи в формате Why / Rejected / Revisit when, новые сверху.
- **Этапы** — [docs/STAGES.md](docs/STAGES.md): этапы 0, 1а и 1б приняты, этапы 2–4 — следующие, до сдачи ([docs/decisions.md](docs/decisions.md), 19.12).
- **Выпуски** — [CHANGELOG.md](CHANGELOG.md) и [метки](https://github.com/zmustafo/finance-ai-bot-mohirdev/tags) `vX.Y.Z` с аннотацией, по одной на выпуск.
- **Журнал работы с ИИ** — [ai-log/raw/](ai-log/raw/): точные промпты, их пишет хук; [ai-log/sessions/](ai-log/sessions/): оценки агента по рубрике, 33 промпта — оценён готовый промпт, который сессия-помощник довела по рубрике до отправки, а не первое слово разработчика ([«Как готовились промпты»](#как-готовились-промпты)); оценки по критериям — [PROGRESS.md](ai-log/PROGRESS.md); [LEARNING.md](ai-log/LEARNING.md): решения, объяснённые разработчику; [COSTS.md](ai-log/COSTS.md): время и расходы.
- **Ошибки и правила** — [docs/lessons.md](docs/lessons.md): что исправили и правило, чтобы не повторить.
- **Дизайн** — [docs/design/](docs/design/README.md): прототип экрана «Долги», его описание и десять снимков.

**Что сделано на интенсиве**

| | Что | Где смотреть |
|---|---|---|
| **До интенсива** | выпуск 0.9.0: Telegram-бот, API на FastAPI, Mini App на React, админ-панель — траты, доходы и долги текстом и голосом<br>продукт начат в марте 2026 года: 140 коммитов с 15.03 по 20.03.2026 в рабочей истории владельца; в этом репозитории той истории нет, сюда перенесён код меткой v0.9.0; подробности — [docs/before-intensive.md](docs/before-intensive.md) | [CHANGELOG.md](CHANGELOG.md), «База до интенсива»; [возможности 0.9.0](#что-умеет-бот) |
| **На интенсиве**, 16–19.12.2026 (`git log`) | план: PRD, вопросы, исследование, архитектура, этапы, прототип экрана<br>этап 0 — пять слабых мест кода v0.9.0 закрыты тестами и правками<br>этап 1а — таблица `debt_links` и сервис долгов<br>этап 1б — перенос старых записей с пробным прогоном и откатом<br>демо-данные и живая ссылка; журнал работы с ИИ<br>тесты: `pytest` — 261 passed, 4 xfailed; `unittest` — 58<br>объём, `git diff --shortstat v0.9.0..HEAD`: код `.py`, `.ts`, `.tsx` — 30 файлов, +1873 / −214 строк; тесты — 19 файлов, +4234 строк | [docs/](docs/), [ai-log/](ai-log/), [CHANGELOG.md](CHANGELOG.md) |
| **Ещё не сделано** | сервис долгов не подключён к боту, API и Mini App; новый экран — прототип; бот на сервер не выведен; этапы 2–4 — следующие, до сдачи | [docs/STAGES.md](docs/STAGES.md) |

**Роль владельца**

- **Роль** — владелец сам планирует, ставит задачи ИИ-агенту, запускает бота, проверяет результат и принимает решения; код и документы пишет ИИ-агент. Это пересказ ответа владельца о своей роли 19.12, не цитата.
- **Что проверяет** — каждый коммит, прототип, план и факт по этапам, средние оценки промптов: со слов владельца 19.12, пересказ; отрывки его слов дословно — [docs/decisions.md](docs/decisions.md#2026-12-19--как-в-репозитории-показана-роль-владельца--слова-владельца-1912-отрывки-что-и-где-показать--вывод-помощника-владельца-не-слово-владельца-допущение), 19.12, «Как в репозитории показана роль владельца».
- **Следы в репозитории:**
  - [docs/decisions.md](docs/decisions.md): 21 запись из 92 опирается на ответ или слово владельца — счёт по заголовку записи, где назван источник решения; команда подсчёта — в той же записи 19.12;
  - приёмка этапов 0, 1а и 1б 17.12 — [docs/decisions.md](docs/decisions.md#2026-12-17--этапы-0-1а-и-1б-приняты-по-сводке-и-тестам-выпуски-091-0100-и-0110--слово-владельца), «Этапы 0, 1а и 1б приняты по сводке и тестам…»;
  - независимая проверка всего репо на выпуске 0.11.5 и правки по ней — выпуск 0.11.7, [CHANGELOG.md](CHANGELOG.md), «Подача для проверяющего и план…», строка Source;
  - работа до интенсива — [docs/before-intensive.md](docs/before-intensive.md).

---

**Оглавление**

- [Для проверяющего: с чего начать](#для-проверяющего-с-чего-начать)
- [Часть 1: продукт](#часть-1-продукт)
  - [Деньги и долги без таблиц](#деньги-и-долги-без-таблиц)
  - [Что умеет бот](#что-умеет-бот)
  - [Пилот «Долги»](#пилот-долги)
- [Часть 2: для инженеров](#часть-2-для-инженеров)
  - [Как устроено](#как-устроено)
  - [Запуск на своём компьютере](#запуск-на-своём-компьютере)
    - [Демо-данные](#демо-данные)
  - [Тесты](#тесты)
  - [Деплой](#деплой)
  - [Как готовились промпты](#как-готовились-промпты)
  - [Документы](#документы)
- [Лицензия](#лицензия)

---

# Часть 1: продукт

## Деньги и долги без таблиц

Учёт денег часто бросают: записывать каждую трату в таблицу долго. Долги между знакомыми — кто кому сколько должен и когда вернёт — держат в голове или в заметках.

Finance AI Bot принимает трату, доход или долг обычным сообщением — текстом или голосом. ИИ разбирает сообщение, ставит категорию и показывает карточку. В базу запись попадает только после «✅ Записать». В Mini App внутри Telegram — главная с балансом месяца, операции, долги, кредиты и ИИ-чат.

## Что умеет бот

<p align="center">
  <img src="docs/readme/01-dashboard.png" alt="Mini App, главная, демо-данные: пользователь «Демо», декабрь 2026 — карточка «Баланс месяца»: +4 000 000 UZS, доходы 8 150 000, расходы 4 150 000, экономия 49%; ниже бюджеты по категориям, кредиты, уровень, финансовый рейтинг и прогноз на месяц — 6 771 053 UZS. Доход и расход здесь уже без долгов, но валюты главная складывает, см. оговорку под снимками" width="220">
  <img src="docs/readme/02-transactions.png" alt="Mini App, вкладка «Мониторинг», демо-данные, прокрутка до обычных операций: по дням — Кофе («Еда и рестораны»), Лампочки («Дом и ремонт»), Проценты по вкладу («Инвестиции»), Мобильная связь («Коммуналка и связь»), Стрижка («Красота и уход»), Наушники («Покупки»), Продукты («Еда и рестораны»), Подарок на день рождения («Подарок»), Аптека («Здоровье»), суммы в сумах. Выше, вне кадра, — операции по долгам с «сум» вместо RUB и USD и итоги, к ним — оговорка под снимками" width="220">
  <img src="docs/readme/03-debts.png" alt="Mini App, «Долги», демо-данные: сверху итог «Я должен» в одной валюте — 2 000 RUB, без 50 USD; итога «Мне должны» нет. Ниже Камола −2 000 RUB; Тимур — 1 500 000 сумов с подписью USD, его 100 USD не видно; Азиз +200 000 UZS; Нодира −50 USD; Жасур — «Все закрыты»" width="220">
</p>
<p align="center"><sub>Настоящий Mini App на своём компьютере, демо-данные вымышленные: главная, «Мониторинг» (прокручен до обычных операций) и долги. Главная — после первого шага этапа 2: доход и расход месяца она считает без долгов — 8 150 000 и 4 150 000 UZS, — но валюты складывает; в демо-данных обычные доходы и расходы только в сумах, поэтому её цифры верны. Остальное — экраны до этапа 2, несколько валют они считают неверно: итоги «Мониторинга» складывают USD и RUB с сумами и считают долги доходом и расходом, операции по долгам в RUB и USD подписаны «сум» (на снимке они выше кадра), у Тимура 1 500 000 UZS подписаны USD, итога «Мне должны» нет. Верно: мне должны 1 700 000 UZS и 100 USD, я должен 50 USD и 2 000 RUB. Каким станет экран долгов — <a href="#пилот-долги">«Пилот «Долги»»</a>. Открыть самому — <a href="#демо-данные">«Демо-данные»</a>.</sub></p>

Снимки прототипа экрана «Долги» — ниже, в разделе [«Пилот «Долги»»](#пилот-долги), и по [живой ссылке](https://zmustafo.github.io/finance-ai-bot-mohirdev/).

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

- **Сейчас** — подробности и сроки — [docs/STAGES.md](docs/STAGES.md); цель — [docs/PRD.md](docs/PRD.md), раздел 2.
  - **План готов:** требования, архитектура, этапы и прототип экрана; владелец 17.12 ответил на вопросы плана ([docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md)).
  - **Этап 0** — пять слабых мест кода v0.9.0 закрыты тестами и правками; принят владельцем 17.12 по сводке и тестам с остатком: вопросы 33 и 37 в [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) — настройка сервера, при выкладке. Выпуск 0.9.1.
  - **Этапы 1а и 1б** приняты владельцем 17.12 по сводке и тестам ([как владелец проверяет работу](docs/decisions.md#2026-12-19--как-в-репозитории-показана-роль-владельца--слова-владельца-1912-отрывки-что-и-где-показать--вывод-помощника-владельца-не-слово-владельца-допущение)), выпуски 0.10.0 и 0.11.0. 1а — тестовые базы, таблица `debt_links` и сервис долгов (выдача, возврат части, «Закрыть», «Отменить», правка, удаление, итоги по валютам). 1б — скрипт переноса старых записей `db/migrate_old_debts.py` с пробным прогоном, отчётом и откатом по метке ([раздел для владельца](#перенос-старых-записей--для-владельца)) — сделан раньше плана, проверен только на вымышленной базе.
  - **Не подключено:** к боту, API и Mini App сервис долгов пока не подключён. Этап 2 начат 19.12: главная считает доход и расход месяца без долгов; замер «сейчас» — [`docs/metric-before.md`](docs/metric-before.md).
  - **Дальше — этапы 2–4, до сдачи; сдача — после них, срок владелец не назвал** — вывод помощника владельца из слов владельца 19.12 ([docs/decisions.md](docs/decisions.md), 19.12). Первым — возврат части старого долга в его валюте (№ 41), потом имя ИИ-модели в настройке и места, найденные по пути (№ 1, 31); порядок — № 31, ответ владельца 17.12 вечером. Расхождение по срокам и откат на вариант 2 больше не действуют ([docs/decisions.md](docs/decisions.md), 17.12, «Сдача 19.12 без нового экрана…»); откат не возвращается — тоже вывод помощника владельца (ДОПУЩЕНИЕ; [docs/decisions.md](docs/decisions.md), 19.12).
- **Что не так в версии 0.9.0** — по коду ошибки в 4 из 5 тестовых сценариев, новый долг в Mini App — 9 шагов; приложение для подсчёта не запускали, подтвердит автотест ([docs/PRD.md](docs/PRD.md), раздел 2).
- **Прототип экрана** — [docs/design/dolgi-prototype.html](docs/design/dolgi-prototype.html), описание — [docs/design/README.md](docs/design/README.md). Это кликабельный прототип на вымышленных данных, а не экран приложения: скачайте файл и откройте его в браузере — двойным щелчком, без сервера, сборки и интернета. Над «телефоном» — переключатели темы, языка (RU / UZ) и сценариев С1–С5, справа — счётчик шагов сценария.

<p align="center">
  <img src="docs/design/screens/01-list-dark.png" alt="Прототип «Долгов»: список, тёмная тема" width="220">
  <img src="docs/design/screens/05-partial-dark.png" alt="Прототип «Долгов»: частичный возврат" width="220">
  <img src="docs/design/screens/10-list-uz-light.png" alt="Прототип «Долгов»: список на узбекском, светлая тема" width="220">
</p>
<p align="center"><sub>Прототип экрана на вымышленных данных, а не экран приложения: список в тёмной теме, частичный возврат, список на узбекском в светлой теме. Все десять снимков — <a href="docs/design/README.md#скриншоты">docs/design/README.md</a>.</sub></p>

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

Строки одинаковы в bash (Linux и Mac) и в Windows PowerShell 5.1 — в нём `cp` означает `Copy-Item`. Перед последней строкой заполните `.env` по комментариям в нём, а в `DATABASE_URL` замените `localhost` на `postgres`: приложение работает внутри compose. Адрес в `git clone` проверен командой `git ls-remote`; строки не запускались — на машине, где проверяли README, нет Docker.

```shell
git clone https://github.com/zmustafo/finance-ai-bot-mohirdev.git
cd finance-ai-bot-mohirdev
cp .env.example .env
docker compose up --build
```

</details>

<details>
<summary><b>Без Docker для приложения — Python и Node на своей машине</b></summary>

Нужны Python 3.12, как в `Dockerfile`, и Node.js 20.19+ или 22.12+ — этого требует Vite 8. После первой строки заполните `.env` по комментариям в нём. База — PostgreSQL 16 из `docker compose up -d --wait postgres`; со своей PostgreSQL 16 эту строку пропустите, а адрес базы впишите в `DATABASE_URL`.

Linux и Mac — bash; строки не запускались; в Ubuntu `python3.12 -m venv` требует пакета `python3.12-venv` (сверено с документацией и архивом пакетов Ubuntu):

```bash
cp .env.example .env
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd mini_app && npm ci && npm run build && cd ..
docker compose up -d --wait postgres
python main.py
```

Windows — PowerShell (Windows PowerShell 5.1). venv здесь не активируется, а npm запускается как `npm.cmd`: так строкам не мешает запрет на запуск скриптов `.ps1`. Строки не запускались:

```powershell
cp .env.example .env
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
cd mini_app
npm.cmd ci
npm.cmd run build
cd ..
docker compose up -d --wait postgres
.venv\Scripts\python main.py
```

Пустой `WEBHOOK_URL` — бот получает сообщения через polling, API — на порту `APP_PORT` (8000). `DEBUG=true` включает подробный журнал, вывод SQL и CORS для любого сайта, но вход в API и тогда — только по подписи Telegram; в production — `DEBUG=false` (`.env.example`). В браузере без Telegram у Mini App нет подписи, и API отвечает 401: Mini App смотрят в Telegram через тестового бота, API проверяют тестами (допущение, вопрос 36 в [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md)). На своём компьютере Mini App открывается и в браузере — на вымышленных данных, см. [«Демо-данные»](#демо-данные).

</details>

### Демо-данные

Mini App можно открыть в обычном браузере на вымышленных данных — без Telegram, настоящего токена бота и `.env`. Демо-пользователь «Демо»: 21 операция текущего месяца и долги из прототипа «Долгов» — Азиз, Тимур, Нодира, Камола и Жасур. Данные — только для своего компьютера, на сервер не попадают.

Нужны:

- Python 3.12, как в `Dockerfile`, и зависимости из `requirements.txt` в своём venv — первые строки блоков ниже;
- Node.js 20.19+ или 22.12+ для сборки `mini_app` — этого требует Vite 8 (поле `engines` в его `package.json`);
- PostgreSQL 16 на `127.0.0.1:5432` с пользователем `postgres`, которому можно создавать базы, — как для тестов; его пароль, если он есть, — в переменной `PGPASSWORD`: в блоках ниже это строка с `PGPASSWORD`, вместо `…` — пароль;
- интернет: скрипт Telegram `telegram-web-app.js` загружается с telegram.org.

Пользователь `postgres` на Linux и Mac — команды не запускались, сверены с документацией PostgreSQL, Ubuntu и Homebrew:

- PostgreSQL из apt (Ubuntu): `postgres` есть, но без пароля, а вход по `127.0.0.1` требует пароль — задайте его: `sudo -u postgres psql -c '\password postgres'`;
- Homebrew: `postgres` нет — главный пользователь базы носит имя вашей учётной записи; добавьте `postgres` с правом создавать базы: `"$(brew --prefix postgresql@16)/bin/createuser" --createdb postgres` — полный путь, потому что Homebrew не кладёт `postgresql@16` в `PATH`.

Linux и Mac — bash; строки не запускались, сверены с документацией Python, npm и PostgreSQL; в Ubuntu `python3.12 -m venv` требует пакета `python3.12-venv` (сверено с документацией и архивом пакетов Ubuntu):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PGPASSWORD=…
python -m scripts.seed_demo
cd mini_app && npm ci && npm run build && cd ..
python -m scripts.demo_app
```

Windows — PowerShell (Windows PowerShell 5.1, есть в Windows). venv здесь не активируется, а npm запускается как `npm.cmd`: так строкам не мешает запрет на запуск скриптов `.ps1`, и менять его не нужно. Засев, сборка и запуск `demo_app` проверены в PowerShell 5.1 на Windows 11, на Python 3.11 из `.venv` (не 3.12, как в `Dockerfile`) и Node.js 24; создание venv, установка зависимостей и `npm.cmd ci` не запускались:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:PGPASSWORD = '…'
.venv\Scripts\python -m scripts.seed_demo
cd mini_app
npm.cmd ci
npm.cmd run build
cd ..
.venv\Scripts\python -m scripts.demo_app
```

Засев создаёт базу `finance_demo`, если её нет; повторный запуск даёт то же состояние без дублей. `scripts.demo_app` запускает API и Mini App на `127.0.0.1:8000` и печатает адрес — его откройте в браузере. Строка «DB_ENCRYPTION_KEY не задан! Генерирую временный ключ…» при засеве и запуске `demo_app` ожидаема: `DEMO_ENV` в `scripts/seed_demo.py` задаёт ключ пустым, и `core/security/field_cipher.py` берёт временный; им шифруются только сообщения чата и бота (`db/models/chat_message.py`, `db/models/bot_message.py`), а в демо-данных их нет.

`scripts/seed_demo.py` пишет долги сервисом долгов, а операции — функцией эндпоинта создания операции; другие базы, кроме `finance_demo` и `finance_test_*` на `127.0.0.1`, адрес с параметрами запроса (`?…`) и адрес, который не разобрать, он не принимает. Если к базе не подключиться, скрипт пишет одной строкой адрес без пароля и что не так: сервер не отвечает — запустите PostgreSQL; пароль не подошёл или пользователя `postgres` нет — задайте пароль в `PGPASSWORD`, для apt и Homebrew — см. выше, для базы из `docker compose` — см. ниже; не хватает прав — если базы `finance_demo` ещё нет, дайте пользователю `postgres` право создавать базы от имени суперпользователя: `ALTER ROLE postgres CREATEDB;`, а если она есть, но создана другим пользователем, удалите её от имени её владельца из другой базы, например `postgres`: `DROP DATABASE finance_demo;` — засев создаст её заново. Эти две команды — SQL для `psql`; они не запускались, сверены с документацией PostgreSQL.

`scripts/demo_app.py` открывает только базу `finance_demo` и только пользователем `postgres`: адрес — из `DEMO_ENV` в `scripts/seed_demo.py`, пароль — из `PGPASSWORD`; другой адрес ему не задать. API он запускает с вымышленными настройками и тестовым токеном бота, как в `tests/conftest.py`; бот не запускается. Вход — initData демо-пользователя, подписанный этим тестовым токеном, в адресе страницы после `#`: параметр `tgWebAppData`, из него initData берёт `telegram-web-app.js`. Адрес действует сутки, потом — запустить скрипт заново.

База из `docker compose up -d --wait postgres` как есть не подходит: в `docker-compose.yml` пользователь `finance_user`, пользователя `postgres` в ней нет, а без него к ней не подключатся ни засев, ни `scripts/demo_app.py`. Чтобы подошла, добавьте в ней пользователя `postgres` с правом создавать базы — команда спросит для него пароль — и этот пароль задайте в `PGPASSWORD`. Строка одинакова в bash и в Windows PowerShell 5.1; она не запускалась: на машине, где проверяли README, нет Docker.

```shell
docker compose exec postgres createuser -U finance_user --createdb --pwprompt postgres
```

Снимки `docs/readme/` для README и живой ссылки снимает тот же скрипт — в Edge без окна, экран 390×844, масштаб 2; «Мониторинг» — прокрученным до первой обычной операции. Playwright нужен только для разработки и в `requirements.txt` не входит; браузер — установленный Edge. Строки ниже в этом виде не запускались. В bash — после `source .venv/bin/activate`:

```bash
pip install playwright==1.66.0
python -m scripts.demo_app --shots
```

В PowerShell:

```powershell
.venv\Scripts\python -m pip install playwright==1.66.0
.venv\Scripts\python -m scripts.demo_app --shots
```

## Тесты

Тесты на pytest — в `tests/`: бот, API и Mini App проверяются на вымышленных данных, платные API подменены, ключи не нужны. Тесты базы, таблицы `debt_links` и сервиса долгов идут на PostgreSQL 16 этого компьютера: сервер `127.0.0.1:5432`, пользователь `postgres`, база `finance_test` — адрес задаёт `tests/conftest.py`, а не `.env`. Пользователь `postgres` и его пароль в `PGPASSWORD` — как в [«Демо-данных»](#демо-данные), там разобраны apt и Homebrew. Свои базы `finance_test_*` тесты создают и удаляют сами, другой хост или имя базы фикстуры не принимают. Каждый тест в docstring говорит, что он защищает. Тесты хуков журнала — в `scripts/`.

`requirements-dev.txt` ставит pytest, playwright и пакеты приложения. Linux и Mac — bash; строки не запускались; в Ubuntu `python3.12 -m venv` требует пакета `python3.12-venv` (сверено с документацией и архивом пакетов Ubuntu):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests
python -m unittest discover -s scripts
```

Windows — PowerShell (Windows PowerShell 5.1), venv без активации. Строки pytest и unittest проверены в PowerShell 5.1 на Windows 11, на Python 3.11 из `.venv` (не 3.12, как в `Dockerfile`); создание venv и установка пакетов не запускались:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests
.venv\Scripts\python -m unittest discover -s scripts
```

Без PostgreSQL тесты базы и сервиса падают с ошибкой подключения, остальные проходят.

Браузерный автотест Mini App — `tests/e2e/`, задел этапа 4: Playwright запускает Microsoft Edge этого компьютера без окна, экран 390×844. У теста своя база `finance_test_e2e` и свой сервер API на свободном порту — порт 8000 он не занимает. Скрипт Telegram подменён заглушкой с initData, подписанным тестовым токеном; другие внешние запросы страницы отменяются. Ему нужны PostgreSQL, как тестам базы, Edge и собранный Mini App (`cd mini_app`, `npm ci`, `npm run build`); без сборки или без пакета `playwright` тест пропускается с причиной. Только он — `.venv\Scripts\python -m pytest tests/e2e`. Шаги и ошибки сценариев считает `tests/scenario_steps.py` по определениям [PRD](docs/PRD.md), раздел 2.

Последний прогон — 19.12.2026, в PowerShell 5.1 на Windows 11, Python 3.11: `pytest` — 261 passed, 4 xfailed (сценарии С2–С5 ещё красные, помечены с причиной — `docs/metric-before.md`), `unittest` — 58 tests OK.

## Перенос старых записей — для владельца

Новая версия считает долги по связям `debt_links`, а у записей версии 0.9.0 связей нет. Поэтому старые записи один раз переносит скрипт `db/migrate_old_debts.py` (этап 1б; правила — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), раздел 3): строки `debts` и `transactions` он не меняет и не удаляет, а добавляет только связи, документы долгов, записанных в Mini App одними операциями, и журнал запуска. Проверен только на вымышленной базе формы v0.9.0 (`tests/test_migrate_old_debts.py`); на настоящей базе его запускает владелец. Порядок — № 27, ответ владельца 17.12 вечером ([docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md); [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), раздел 4):

1. **Копия.** Остановите старую версию (бот и Mini App; вопрос 44), чтобы в базу больше ничего не писалось, и сделайте резервную копию базы (например, `pg_dump`).
2. **Пробный прогон и отчёт.** `python -m db.migrate_old_debts` печатает, что будет добавлено, и отчёт: что останется без связи и почему, переплаты, коды валют не из списка, долги, где найденных возвратов больше или меньше погашенного, операции к удалённым долгам. В базе ничего не меняется.
3. **Перенос.** `python -m db.migrate_old_debts --apply` — одной транзакцией: при сбое в базе ничего не меняется. Скрипт печатает метку запуска — сохраните её. Повторный запуск ничего не добавляет.
4. **При беде — откат.** `python -m db.migrate_old_debts --rollback <метка>` удаляет только то, что добавил этот запуск. Если после переноса долги уже менялись в приложении, откат откажет и ничего не удалит — тогда базу возвращают из копии шага 1.
5. **Новая версия** — только после переноса: до него она откажет в возврате на старый долг («сначала перенос»).

База — `DATABASE_URL` из настроек приложения; чтобы сначала прорепетировать на копии, задайте для команды `DATABASE_URL` копии. Если в выводе есть строка «DB_ENCRYPTION_KEY не задан!…», переносу она не мешает: скрипт не читает и не пишет зашифрованные поля — тексты сообщений бота и чата.

## Деплой

Живая ссылка — [страница на GitHub Pages](https://zmustafo.github.io/finance-ai-bot-mohirdev/) с прототипом экрана «Долги» и снимками настоящего Mini App, данные вымышленные. Бот на сервер не выведен: на интенсиве не выводим ([решение](docs/decisions.md#2026-12-17--бота-на-сервер-на-интенсиве-не-выводим)). [docs/DEPLOY.md](docs/DEPLOY.md) — инструкция деплоя бота на Railway (база v0.9.0 и правки этапа 0), откат бота и живой ссылки.

При развёртывании за прокси задайте `FORWARDED_ALLOW_IPS` — адреса или сеть прокси, не `*`: без этой настройки за прокси все пользователи получат один адрес — общий лимит запросов и общую блокировку, вместе с вебхуком; при запуске сервер предупредит об этом в журнале. Значение для Railway — вопрос 37 в [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md). Для режима вебхука нужен `WEBHOOK_SECRET` — 1–256 знаков `A-Z`, `a-z`, `0-9`, `_`, `-`: Telegram присылает его в заголовке каждого запроса, а без него бот в режиме вебхука не запускается. Значения — только в `.env` (образец — `.env.example`), шаги — в [docs/DEPLOY.md](docs/DEPLOY.md).

## Как готовились промпты

- Направление, ответы и решения — разработчика.
- Черновик промпта по его словам пишет помощник — отдельная сессия Claude; в журналах это «помощник владельца» или «сессия-помощник».
- Два независимых проверяющих — тоже сессии Claude — оценивают черновик по рубрике раздела 3 [AGENTS.md](AGENTS.md); промпт уходит, когда по всем четырём критериям 5.
- Агент, который работает в репо, ставит промпту свою оценку в конце ответа; спорное идёт разработчику вопросом.
- [ai-log/raw/](ai-log/raw/) — точная запись каждого промпта, её пишет хук; [ai-log/sessions/](ai-log/sessions/) — оценки агента по той же рубрике.
- Из 33 промптов в [ai-log/sessions/](ai-log/sessions/) у 26 агент оценил хотя бы один критерий ниже 5; промпты считаны по строкам `**Score:**`, как в `scripts/prompt_stats.py`; оценки по критериям — [ai-log/PROGRESS.md](ai-log/PROGRESS.md).
- Журнал ведётся с 17.12.2026: первая запись в [ai-log/raw/](ai-log/raw/) — 17.12, 00:12; в `git log` файл с ней — с 17.12 (`e9816e5`).

## Документы

[PRD](docs/PRD.md) · [Архитектура](docs/ARCHITECTURE.md) · [Этапы](docs/STAGES.md) · [Решения](docs/decisions.md) · [Открытые вопросы](docs/OPEN_QUESTIONS.md) · [Исследование](docs/RESEARCH.md) · [Прототип «Долгов»](docs/design/README.md) · [Изменения](CHANGELOG.md) · [Журнал промптов](ai-log/) · [Расходы на ИИ](ai-log/COSTS.md) · [Журнал учёбы](ai-log/LEARNING.md)

## Лицензия

Код — под [GNU AGPL-3.0](LICENSE).

<sub>Сделано по шаблону Mohirdev end-to-end, см. [guide/README.md](guide/README.md).</sub>
