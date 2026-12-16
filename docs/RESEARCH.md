# Исследование — пилот «Долги»

> Фаза 2. У каждого факта есть ссылка, дата проверки стоит в «Источниках». Факты и мнения разделены: помеченное «Мнение» и раздел 5 — выводы, а не факты.

- **Дата:** 2026-12-17
- **Вопрос:** как устроить «одну правду» о долгах, как её проверить и как показать «до» и «после» (`docs/PRD.md` 0.1, `docs/brainstorm/01-dolgi.md`).
- **Как искали:** по официальной документации и страницам продуктов (поиск и чтение страниц), по реестрам PyPI и npm и по коду репозитория. Внешние страницы проверены 2026-12-17 по системным часам. Помета «не подтверждено» стоит на страницах, которые не открылись, и на фактах только из сниппетов поиска. Запросы — в конце файла, выбор источников — в `ai-log/LEARNING.md`.
- **Код:** ссылки вида `файл:строка` ведут на код v0.9.0 в этом репозитории. Код прочитан 2026-12-17, приложение не запускали.

## 1. Похожие продукты

| Продукт | Как записать долг | Частичный возврат | Итоги в разных валютах | Хорошо (мнение) | Плохо (мнение) |
|---|---|---|---|---|---|
| [Splitwise](https://apps.apple.com/us/app/splitwise/id458023433) (группы и пары) | расход, долговая расписка (IOU) или неформальный долг — в любой валюте | погашение — отдельная запись: в API у расхода список `repayments` (`from`, `to`, `amount`) ([API](https://dev.splitwise.com/)) | по умолчанию раздельно, например «вы должны $12.45, вам должны £8.72». В API баланс друга — список `{currency_code, amount}`, по элементу на валюту. Пересчёт в одну валюту — только в Pro, по текущему курсу; он задевает прошлые и закрытые расходы ([справка](https://kb.splitwise.com/balances-and-expenses/how-can-i-manage-a-friendship-or-group-with-multiple-currencies)) | итоги по валютам без скрытых курсов | пересчёт меняет старые суммы, в том числе у других людей |
| [Tricount](https://tricount.com/expense-tracker-features/multi-currency-support) (группы) | расход в той валюте, в которой платили | на странице не описан | сводит траты в одну валюту группы | удобно в поездке | исходная сумма долга теряется в пересчёте |
| [Settle Up](https://apps.apple.com/app/id737534985) (группы) | расходы группы; друзья видят баланс в браузере | считает наименьшее число переводов, чтобы закрыть все долги | «все валюты по курсу» — слова отзыва, а не разработчика; не подтверждено | минимум переводов | официального описания валют нет |
| [Debt Tracker: Who Owes Me?](https://apps.apple.com/app/id1632402707) (iOS) | долг на контакт внутри приложения, в нескольких валютах | несколько платежей на один долг; когда сумма платежей равна долгу, статус «оплачен» ставится сам | баланс по контакту и общий баланс; как складываются разные валюты — не написано | «долг + платежи», остаток виден всегда | общий итог при разных валютах неясен |
| [My Debts Manager](https://apps.apple.com/app/id692810052) (iOS) | займы, долги и возвраты между друзьями; причина записи, напоминание о сроке | возвраты — записи, виден баланс по человеку | на странице не сказано | баланс по человеку и причина записи | о валютах данных нет |
| [MoneyWallet](https://edmaxprime.github.io/moneywallet/user-guide/debts) (Android, открытый код) | сумма, дата возврата, люди; можно сразу создать парную операцию | кнопка «Pay» и полоса прогресса; как платёж попадает в прогресс — не описано | на странице не описано | долг связан с обычной операцией | документация неполная |
| [Mr Debts](https://github.com/Lloople/bot-mr-debts) (Telegram-бот) | фразой в чате («@name owes me 200», «I paid 300 to @name») или командой `/debt` | фразой «@name paid me 25» или командой `/paid`. README не делит фразы на «долг» и «возврат»: каждая сдвигает баланс пары | `/balance`; валюта — $, € или £, одна на группу | запись одной фразой | одна валюта на группу, нет срока |

Не подтверждено: справка двух приложений отдала ошибку 403, факты взяты только из сниппетов поиска. [Wallet by BudgetBakers](https://support.budgetbakers.com/hc/en-us/articles/7149520322706-Setting-up-Debts-and-Loans): раздел долгов, частичные записи к долгу. [Money Lover](https://moneylover.zendesk.com/hc/en-us/articles/36403994024345): долги — операции Debt, Loan, Repayment, Debt Collection.

### Click, Payme, Uzum
Вопрос: ведут ли платёжные приложения Узбекистана учёт личных долгов между людьми.
- **Click.** В описании приложения есть запрос денег у другого пользователя Click по номеру телефона или карты. Это просьба о переводе, а не учёт долга. Ещё там «Friend's Help» (попросить друга оплатить) и «Loan Repayment» (погашение банковских кредитов). Учёта личных долгов в описании нет ([App Store](https://apps.apple.com/us/app/click-superapp-wallet-payments/id768132591), [FAQ](https://click.uz/en/faq)).
- **Payme.** В описании — переводы с карты на карту, автоплатежи, контроль доходов и расходов; запроса денег и раздела долгов нет ([App Store](https://apps.apple.com/us/app/payme-%D0%BF%D0%B5%D1%80%D0%B5%D0%B2%D0%BE%D0%B4%D1%8B-%D0%B8-%D0%BF%D0%BB%D0%B0%D1%82%D0%B5%D0%B6%D0%B8/id1093525667)). Сайт payme.uz не прочитан.
- **Uzum.** На странице карты Uzum Bank — переводы между картами без комиссии, личных долгов нет ([uzumbank.uz](https://uzumbank.uz/en/card/)). Uzum Nasiya — рассрочка от банка ([App Store](https://apps.apple.com/us/app/uzum-nasiya-muddatli-tolov/id1579281935), только по сниппету, страница не прочитана).
- **Вывод (мнение).** На прочитанных официальных страницах ни один из трёх не ведёт личные долги. Это не доказывает, что такой функции нет: проверить вручную в самих приложениях.

### Что взять у похожих (мнение)
- Итоги по валютам — раздельно, как Splitwise по умолчанию: «вам должны 500 000 сум и 100 $».
- Частичный возврат — отдельная запись платежа; остаток = сумма − платежи (Debt Tracker, Splitwise).
- Запись одной фразой в чате работает (Mr Debts). Но у него нет подтверждения, а у нас карточка подтверждения уже есть.

## 2. Трудные места

### а) Модель данных «одной правды»
**Факты (код):**
- `debts` — документ долга. Поля: направление `i_owe` / `they_owe`, имя, `amount`, `paid_amount`, `currency` (`String(3)`, по умолчанию `UZS`), срок, статус. Строк платежей нет (`db/models/debt.py`).
- `transactions` — операции. Поля: `type` (`income` / `expense`), сумма, валюта, `source` (у долгов — `debt_given`, `debt_taken`, `debt_returned`, `debt_paid`), `person_name` (может быть пустым) (`db/models/transaction.py:25–36`). Таблицы между собой не связаны (`docs/brainstorm/01-dolgi.md`).

**Факты (внешние):**
- PostgreSQL не переписывает таблицу при `ADD COLUMN`, если у колонки нет значения по умолчанию или оно неизменяемое (non-volatile). Форма `ADD COLUMN IF NOT EXISTS` поддерживается ([PostgreSQL](https://www.postgresql.org/docs/current/sql-altertable.html)).
- Как у других. Splitwise хранит записи и считает баланс по ним ([API](https://dev.splitwise.com/)). Debt Tracker хранит долг и платежи к нему ([App Store](https://apps.apple.com/app/id1632402707)). Mr Debts ведёт только журнал движений ([README](https://github.com/Lloople/bot-mr-debts)).

| Вариант | Как | Плюсы | Минусы |
|---|---|---|---|
| 1. Журнал операций по человеку | Каждое движение (дал, взял, мне вернули, я вернул) — строка `transactions` с `person_name`. Баланс = сумма по человеку и валюте. В `debts` больше не пишем | одна таблица, поэтому правда одна по построению; история складывается сама | срок и статус конкретного долга хранить негде, а они нужны для F10. Бот и ИИ-чат читают `debts` — их придётся переписать. Главной придётся отличать долги от дохода по `source` (F6) |
| 2. Документ долга + платежи | `debts` остаётся документом: сумма, валюта, срок, статус. Каждый платёж — строка `transactions`, связанная с долгом новой колонкой `debt_id` (может быть пустой). `paid_amount` = сумма связанных платежей; пишется в той же транзакции базы | только добавления: одна колонка без значения по умолчанию, таблица не переписывается. Срок и статус на месте. Так же устроены Debt Tracker и банковские кредиты | нужно правило для возврата «Сардор вернул 50 000», если у человека несколько долгов: например, гасить самый старый в этой валюте |

**Рекомендация (мнение): вариант 2.** Все каналы — бот, ИИ-разбор и Mini App — пишут через одну функцию сервиса. В одной транзакции базы она создаёт или гасит долг и пишет операцию. Итоги считаются по человеку и валюте. Тест на «одну правду»: у каждого долга `paid_amount` равен сумме связанных платежей, а итог на вкладке, в боте и на главной совпадает.

### б) Старые записи без потерь
**Факты:**
- Миграций нет: в `db/migrations/` только `env.py` и `script.py.mako`. Схему создаёт `create_all`, а новые колонки при старте API добавляют команды `ALTER TABLE … ADD COLUMN IF NOT EXISTS` (`api/main.py:35–53, 93–100`).
- Для базы, у которой миграций не было, Alembic советует построить схему через `create_all`, а затем выполнить `alembic stamp head`, то есть пометить базу последней ревизией ([Alembic cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html)).
- О данных Alembic пишет, что его миграции задуманы для изменений схемы. Перенос данных он советует держать отдельно от цепочки ревизий — отдельным скриптом или переносом на лету ([там же](https://alembic.sqlalchemy.org/en/latest/cookbook.html)).
- С ключом `--sql` миграция печатается как SQL-скрипт и не выполняется, её можно прочитать до запуска ([Alembic offline](https://alembic.sqlalchemy.org/en/latest/offline.html)).

| Вариант | Плюсы | Минусы |
|---|---|---|
| 1. Читать оба источника | данные не трогаем вообще | «две правды» остаются в коде навсегда: каждый, кто читает долги, склеивает `debts` и старые `transactions`, а тестов вдвое больше |
| 2. Отдельный скрипт переноса | старые записи один раз приводятся к новой модели. Пробный режим (`--dry-run`) включён по умолчанию и показывает, что изменится. Повторный запуск ничего не дублирует: скрипт берёт только записи без `debt_id`. Откат — удалить созданное скриптом по метке. Проверка — на вымышленной базе | скрипт и тесты к нему — отдельная работа. На настоящей базе его запускает владелец, сделав резервную копию (`docs/OPEN_QUESTIONS.md`, № 3) |
| 3. Первая миграция Alembic с данными | всё в одном механизме | базе без миграций сначала нужна базовая ревизия (`stamp head`). Сам Alembic советует держать данные отдельно. Риск для требования «текущую базу не ломать» |

**Рекомендация (мнение): вариант 2.** Схему меняем тем же способом, что уже есть в коде: одна команда `ALTER TABLE … ADD COLUMN IF NOT EXISTS` при старте. Данные переносим отдельным скриптом. Переход на Alembic (`create_all` + `stamp head`) — после пилота, отдельным решением.

### в) Возврат голосом и текстом
**Факты (код):**
- Голос распознаёт Yandex SpeechKit v1 (`stt:recognize`). Каждое голосовое уходит на распознавание дважды, параллельно на `uz-UZ` и `ru-RU`, а лучший вариант выбирает Claude (`bot/handlers/voice.py:3, 58–61`).
- Разбор: Claude возвращает JSON текстом. Типы — `expense`, `income`, `debt_gave`, `debt_received`, `credit`, `unknown` (`core/ai/parser.py:20`). Возврат («… qaytardi») сейчас размечается как `income` или `expense` и с долгом не связан (`core/ai/parser.py:45–61`).
- В боте уже есть карточка подтверждения «✅ Записать / ✏️ Изменить / ❌ Отмена» (`bot/keyboards/confirm.py:8–10`).
- Модель `claude-haiku-4-5-20251001` зашита в пяти местах. Во всех пяти ответ читается как `response.content[0].text`: `api/routers/ai_chat.py:63`, `core/ai/analytics.py:35`, `core/ai/parser.py:236`, `core/ai/pulse.py:141`, `core/ai/vision.py:65`.

**Факты (внешние):**
- SpeechKit знает `uz-UZ` (узбекский, латиница) и `ru-RU`; определять язык умеет только API v3 ([SpeechKit](https://aistudio.yandex.ru/docs/en/speechkit/stt/models)). Синхронное распознавание стоит $0.0013327867 за 15 секунд; отрезок короче округляется до 15 секунд. Цена в долларах — для клиентов Iron Hive doo Beograd и Direct Cursus Technology L.L.C., клиенты Yandex.Cloud LLC платят в рублях ([SpeechKit, цены](https://aistudio.yandex.ru/docs/en/speechkit/pricing)).
- Модель и её замена — в разделе 4.
- Structured outputs — ответ строго по JSON-схеме (`output_config.format`) или строгий вызов инструмента (`strict: true`). Их поддерживают и Haiku 4.5, и Haiku 5.5 ([Anthropic](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)). В репо `anthropic==0.40.0` (2024-11-28), последняя версия — 2.22.0 (2026-12-16). Есть ли нужный параметр в 0.40.0 — не проверено.
- Поле Pydantic `Literal[...]` принимает только перечисленные значения, иначе — `ValidationError` с типом `literal_error` ([Pydantic](https://pydantic.dev/docs/validation/latest/api/pydantic/standard_library_types/)).

| Вариант | Плюсы | Минусы |
|---|---|---|
| 1. JSON текстом + проверка Pydantic | SDK и модель не меняются. Новые типы «мне вернули» и «я вернул» — с человеком, суммой и валютой. Неверный ответ отсекается до записи | модель может вернуть не-JSON — нужен ответ «не понял, уточните» |
| 2. Structured outputs | схему гарантирует API | нужно обновить SDK с 0.40 до 2.x (новая мажорная версия) и проверить все пять вызовов |
| 3. Перейти на Haiku 5.5 | за токен в 10 раз дешевле | меняются все пять ИИ-функций, а не только долги (раздел 4) |

**Рекомендация (мнение): вариант 1.** Разбор возвращает тип возврата, человека, сумму и валюту. Бот показывает карточку: «Сардор вернул 50 000 сум. Погасить его долг (осталось 300 000)?» — и пишет только после «✅». Имя модели — вынести в одну настройку (`docs/OPEN_QUESTIONS.md`, № 1). Варианты 2 и 3 — после пилота.

### г) Итоги в нескольких валютах без пересчёта
**Факты:**
- Splitwise по умолчанию показывает итоги раздельно по валютам. Пересчёт есть только в Pro и задевает прошлые расходы ([справка](https://kb.splitwise.com/balances-and-expenses/how-can-i-manage-a-friendship-or-group-with-multiple-currencies)). В API баланс — список по валютам ([API](https://dev.splitwise.com/)).
- Tricount сводит всё в одну валюту группы ([Tricount](https://tricount.com/expense-tracker-features/multi-currency-support)).
- Код. API долгов принимает валюту — любую строку до 10 символов: `currency: str = Field("UZS", max_length=10)` в `DebtCreate` и `DebtTxCreate` (`api/routers/debts.py:35, 204`). Колонки валюты в базе — `String(3)` (`db/models/debt.py`, `db/models/transaction.py:29`). ИИ-разбор операций знает `UZS`, `RUB`, `USD` (`core/ai/parser.py:164`).
- Поле `Literal` в Pydantic — см. пункт в).

Варианты:
1. Раздельные итоги, без курсов — как Splitwise по умолчанию.
2. Пересчёт в одну валюту по курсу, как в Tricount и Splitwise Pro. Нужны источник курса и правило округления, а суммы со временем «плывут».

**Рекомендация (мнение): вариант 1** — он совпадает с допущением 5 в `docs/PRD.md`. В API — `currency: Literal["UZS", "USD", "RUB"]`, объявленный в одном месте для бота, ИИ и Mini App: валюта длиннее трёх букв не дойдёт до базы. Сейчас значение из 4–10 символов API пропускает, а база отвергает. Это, вероятно, ошибка 500 вместо понятного ответа (вывод по коду, не запускали).

### д) Экран Mini App «Дать / Взять»
**Факты (Telegram, [Mini Apps](https://core.telegram.org/bots/webapps)):**
- Тема: `colorScheme`, `themeParams` и CSS-переменные `--tg-theme-*` (`bg_color`, `text_color`, `hint_color`, `button_color`, `button_text_color`, `secondary_bg_color` и другие). Часть цветов добавлена в Bot API 7.0–7.10.
- Главная кнопка внизу (BottomButton, раньше MainButton; переименована в 7.10): `setText`, `show` / `hide`, `onClick` / `offClick`, `enable` / `disable`, `showProgress` / `hideProgress`. С 7.10 есть вторая кнопка — SecondaryButton.
- Кнопка «Назад» (BackButton, с 6.1): `show` / `hide` / `onClick` / `offClick`.
- Вибрация (HapticFeedback, с 6.1): `impactOccurred` (`light` … `soft`), `notificationOccurred` (`error`, `success`, `warning`), `selectionChanged`.
- Безопасные зоны (с 8.0): `safeAreaInset`, `contentSafeAreaInset`, CSS-переменные и события `safeAreaChanged`, `contentSafeAreaChanged`.
- `isVersionAtLeast(version)` проверяет, поддерживает ли клиент нужную функцию.
- Bot API 8.0 вышел 17.11.2024 ([changelog](https://core.telegram.org/bots/api-changelog)).

**Факты (код):**
- Mini App подключает `telegram-web-app.js` (`mini_app/index.html:7`) и обращается к `window.Telegram.WebApp` напрямую: `ready`, `expand`, безопасные зоны и их события, `close` (`mini_app/src/App.tsx:107–117`, `mini_app/src/components/NeedsRegistration.tsx:13`). Ещё она читает `colorScheme` (`mini_app/src/App.tsx:94`). Главная кнопка, BackButton, HapticFeedback и `themeParams` не используются.
- `@twa-dev/sdk` есть в зависимостях, но в `mini_app/src` не импортируется. Его последняя версия 8.0.2 вышла 2025-02-05 ([npm](https://registry.npmjs.org/@twa-dev/sdk)). Альтернатива, `@telegram-apps/sdk-react`, — версия 3.3.9 ([npm](https://registry.npmjs.org/@telegram-apps/sdk-react/latest)).

Варианты:
1. Кнопки Telegram. «Сохранить» — главная кнопка: крутится, пока идёт сохранение, и выключена, пока форма заполнена неверно. «Назад» закрывает лист, на успех и ошибку — вибрация, цвета — из темы.
2. Только кнопки на самой странице. Работает и вне Telegram: в демо на лендинге и в автотестах.

**Рекомендация (мнение).** Основа — кнопки на странице (вариант 2). Внутри Telegram, если `isVersionAtLeast` подтверждает версию, поверх включаются главная кнопка, «Назад» и вибрация (вариант 1). Новую библиотеку не добавлять: прямой `window.Telegram.WebApp` уже работает. Неиспользуемый `@twa-dev/sdk` убрать отдельной правкой.

### е) Тесты и замер «до» и «после»
**Факты:**
- FastAPI. Async-тесты — `httpx.AsyncClient` с `ASGITransport` и маркер `@pytest.mark.anyio`. Подмена зависимостей — `app.dependency_overrides` ([async-тесты](https://fastapi.tiangolo.com/advanced/async-tests/), [подмена зависимостей](https://fastapi.tiangolo.com/advanced/testing-dependencies/)).
- SQLAlchemy. Приём «Joining a Session into an External Transaction» откатывает всё, что тест записал. Для `AsyncSession` он в документации не описан — не подтверждено ([SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html)).
- SQLite. У `ALTER TABLE` есть только форма `ADD COLUMN column-def`, без `IF NOT EXISTS` ([SQLite](https://www.sqlite.org/lang_altertable.html)). Значит, на SQLite старт API (`api/main.py`) не пройдёт.
- PostgreSQL для тестов. testcontainers-python поднимает его в контейнере, для этого нужен Docker ([testcontainers](https://testcontainers-python.readthedocs.io/en/latest/)). В GitHub Actions PostgreSQL запускается как сервисный контейнер, только на Linux-раннерах ([GitHub Docs](https://docs.github.com/en/actions/using-containerized-services/creating-postgresql-service-containers)).
- aiogram. `Dispatcher.feed_update(bot, update)` прогоняет апдейт через диспетчер ([aiogram](https://docs.aiogram.dev/en/latest/dispatcher/dispatcher.html)). Набор `aiogram.test` (поддельный Telegram, который помнит состояние) помечен экспериментальным и появился в 3.33.0 от 2026-11-19 ([testing](https://docs.aiogram.dev/en/latest/dispatcher/testing.html), [changelog](https://docs.aiogram.dev/en/latest/changelog.html)). В репо — aiogram 3.15.0.
- Vitest требует Vite не ниже 6.4.0 и Node.js не ниже 22.12.0 ([Vitest](https://vitest.dev/guide/)). В `Dockerfile:2` Mini App собирается на `node:20-slim`. React Testing Library ставится как `@testing-library/react` и `@testing-library/dom` ([RTL](https://testing-library.com/docs/react-testing-library/intro/)).
- Playwright:
  - `page.route()` с `route.fulfill()` подменяют ответы API без правки приложения ([mock](https://playwright.dev/docs/mock));
  - `page.screenshot()` делает снимок, `toHaveScreenshot()` сравнивает его с эталоном ([screenshots](https://playwright.dev/docs/screenshots), [visual comparisons](https://playwright.dev/docs/test-snapshots));
  - `page.addInitScript()` выполняет скрипт раньше скриптов страницы — так подставляется заглушка `window.Telegram.WebApp` ([Page API](https://playwright.dev/docs/api/class-page#page-add-init-script));
  - `devices[...]` эмулирует телефон ([emulation](https://playwright.dev/docs/emulation)).

| Что | Вариант 1 | Вариант 2 | Рекомендация (мнение) |
|---|---|---|---|
| База для тестов | PostgreSQL (Docker с testcontainers, локальная установка или сервис в CI) | SQLite в памяти | PostgreSQL. SQLite не выполнит стартовые `ALTER … IF NOT EXISTS`, а «одна правда» — это SQL-запросы, которые надо проверять на той же СУБД. Где запускать — `docs/OPEN_QUESTIONS.md`, № 9 |
| Бот | `feed_update` с ботом-заглушкой на 3.15.0 | `aiogram.test` (нужно обновление до 3.33+) | `feed_update` — aiogram обновлять не нужно |
| Mini App, сценарии С1–С5 | Playwright против настоящего API и тестовой PostgreSQL | Playwright с подменой API (`page.route`) | против настоящего API: ошибки «двух правд» живут в бэкенде, и подмена API их спрячет. Подмена — для демо и проверки вёрстки |

**Как автотест считает шаги и ошибки (мнение).** Каждое действие сценария идёт через одну функцию-обёртку, и она увеличивает счётчик. Действие — это нажатие, заполненное поле или отправленное сообщение; так шаг определён в `docs/PRD.md`. Ошибка — неверный или пропавший итог, тупик (нет кнопки, чтобы продолжить) или падение. «До» — тот же сценарий на теге `v0.9.0`, «после» — на ветке пилота, на одних и тех же вымышленных данных. `page.screenshot()` сохраняет экран каждого шага в папку отчёта. Для «до» и «после» нужны снимки, а не `toHaveScreenshot`: экраны и должны различаться.

### ж) Лендинг на GitHub Pages
**Факты:**
- Лимиты Pages. Сайт — до 1 ГБ. Трафик — мягкий лимит 100 ГБ в месяц. Сборки — мягкий лимит 10 в час; он не касается своего workflow в GitHub Actions. Деплой — до 10 минут. Pages не предназначен для бизнеса, магазинов и SaaS, для паролей и номеров карт ([GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)).
- Сайты на `github.io` открываются по HTTPS автоматически ([GitHub Docs](https://docs.github.com/en/pages/getting-started-with-github-pages/securing-your-github-pages-site-with-https)).
- Vite. Для адреса `https://<USERNAME>.github.io/<REPO>/` задают `base: '/<REPO>/'` и деплоят через GitHub Actions ([Vite](https://vite.dev/guide/static-deploy)). В репо `base: './'` (`mini_app/vite.config.ts`); об относительном `base` страница не пишет.
- Vite. `vite build --mode demo` берёт настройки из `.env.demo`. В код попадают только переменные с префиксом `VITE_`, поэтому секреты в них класть нельзя ([Vite env](https://vite.dev/guide/env-and-mode)).
- MSW. Команда `npx msw init <public> --save` кладёт `mockServiceWorker.js` в публичную папку. Затем `setupWorker(...handlers)` и `await worker.start()` до отрисовки приложения. Service Worker работает только по HTTPS ([MSW](https://mswjs.io/docs/integrations/browser)). Работает ли он в подкаталоге `/<REPO>/` без настройки — не подтверждено.

| Вариант | Плюсы | Минусы |
|---|---|---|
| 1. Демо-сборка + MSW | Mini App можно потрогать на вымышленных данных, бэкенд не нужен; те же обработчики пригодятся в тестах вёрстки | Service Worker в подкаталоге Pages надо проверить первым делом |
| 2. Демо-сборка с поддельным API-клиентом (по `import.meta.env.VITE_DEMO`) | без Service Worker, подкаталог не мешает | в коде приложения появляется вторая ветка API-клиента |
| 3. Только скриншоты и видео | никакого риска | потрогать нельзя, а решение о лендинге (`docs/decisions.md`, 17.12) обещает интерфейс, который можно потрогать |

**Рекомендация (мнение): вариант 1.** Этап начать с проверки MSW на Pages в подкаталоге; не заработает за час — вариант 2. Вариант 3 — запасной.

## 3. Стек и инструменты

### Для пилота
| Вариант | Плюсы | Минусы | Цена | Источник |
|---|---|---|---|---|
| 1. Текущий стек, только добавления: aiogram 3.15, FastAPI 0.115, SQLAlchemy 2.0, PostgreSQL, React 19 + Vite 8, Claude Haiku 4.5, SpeechKit | код знаком; голосовой ввод и текущая база остаются (бриф :73); до сдачи нет риска от обновлений | старые версии; нет `aiogram.test`; в SDK Anthropic нет новых помощников | новых затрат нет | версии — таблица ниже |
| 2. Обновить то, что трогает пилот: aiogram 3.34, FastAPI 0.168, SQLAlchemy 2.1, anthropic 2.x, Haiku 5.5 | новые возможности; модель за токен в 10 раз дешевле | крупные обновления без тестов, и всё за 10 дней. У `anthropic` меняется мажорная версия. FastAPI 0.168.1 требует Starlette ≥ 1.6.0 (сейчас < 0.42.0), aiogram 3.34 — другой диапазон aiohttp | ИИ дешевле, но уходит время | [PyPI](https://pypi.org/), раздел 4 |

**Рекомендация (мнение): вариант 1.** Обновления — отдельным этапом, когда их подстрахуют тесты пилота (`docs/OPEN_QUESTIONS.md`, № 10).

### На будущее (не пилот): магазины приложений (бриф :41–43)
| Вариант | Что переносится из пилота | Плюсы | Минусы | Цена | Источник |
|---|---|---|---|---|---|
| Mini App (сейчас) | всё | без модерации магазинов; с Bot API 8.0 — полноэкранный режим и ярлык на домашний экран (`addToHomeScreen`) | нет страницы в App Store и Google Play | $0 | [Bot API changelog](https://core.telegram.org/bots/api-changelog) |
| PWA + Google Play через TWA | бэкенд целиком, интерфейс на React — почти целиком | один код для сайта и Android. TWA собирает Bubblewrap, а сайт с приложением связывает Digital Asset Links. На iOS пуш-уведомления получает только сайт, добавленный на домашний экран (iOS 16.4+) | вне Telegram нет `initData`, нужен свой вход: сейчас API проверяет заголовок `X-Telegram-Init-Data` (`mini_app/src/api/client.ts:12–15`). В App Store мешает правило 4.2: приложение должно давать больше, чем переупакованный сайт | Google Play — $25 один раз | [TWA](https://developer.chrome.com/docs/android/trusted-web-activity/overview), [Bubblewrap](https://developer.chrome.com/docs/android/trusted-web-activity/quick-start), [WebKit](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/), [Apple 4.2](https://developer.apple.com/app-store/review/guidelines/), [Google Play](https://support.google.com/googleplay/android-developer/answer/6112435) |
| Expo (React Native) | бэкенд, API-клиент, типы, логика итогов; интерфейс придётся переписать на компоненты React Native (мнение) | оба магазина: EAS Build собирает, EAS Submit отправляет; веб — через `react-native-web` | новый интерфейс и тот же вопрос входа без Telegram | Apple — $99 в год, Google Play — $25 один раз; цены EAS не проверялись | [EAS Build](https://docs.expo.dev/build/introduction/), [EAS Submit](https://docs.expo.dev/submit/introduction/), [Expo web](https://docs.expo.dev/workflow/web/), [Apple Developer Program](https://developer.apple.com/programs/whats-included/) |

**Мнение.** В любом варианте бэкенд и «одна правда» переносятся целиком, так что работа пилота не пропадёт. Выбор — после интенсива (`docs/OPEN_QUESTIONS.md`, № 11).

### Версии того, что трогает пилот
Закреплённые версии взяты из `requirements.txt`, точные версии Mini App — из `mini_app/package-lock.json`. Столбец «Сейчас» — последняя стабильная версия в реестре на 2026-12-17 ([PyPI](https://pypi.org/), [npm](https://www.npmjs.com/)).

| Пакет | В репо (дата выпуска) | Сейчас (дата выпуска) |
|---|---|---|
| aiogram | 3.15.0 (2024-11-17) | 3.34.0 (2026-11-22) |
| fastapi | 0.115.6 (2024-12-03) | 0.168.1 (2026-12-14) |
| uvicorn | 0.34.0 (2024-12-15) | 0.58.0 (2026-12-16) |
| sqlalchemy | 2.0.36 (2024-10-16) | 2.1.10 (2026-12-04) |
| asyncpg | 0.30.0 (2024-10-20) | 0.32.0 (2026-10-06) |
| alembic | 1.14.0 (2024-11-04) | 1.20.1 (2026-10-22) |
| anthropic | 0.40.0 (2024-11-28) | 2.22.0 (2026-12-16) |
| pydantic-settings | 2.7.0 (2024-12-13) | 2.16.4 (2026-12-03) |
| httpx | 0.28.1 (2024-12-06) | 0.29.0 (2026-11-26) |
| react, react-dom | 19.2.4 | 19.3.1 |
| @twa-dev/sdk | 8.0.2 | 8.0.2 |
| axios | 1.13.6 | 1.22.0 |
| framer-motion | 12.36.0 | 15.0.3 |
| tailwindcss | 4.2.1 | 4.3.5 |
| vite | 8.0.0 | 8.4.4 |
| @vitejs/plugin-react | 6.0.1 | 6.3.1 |
| typescript | 5.9.3 | 7.0.2 |

- У Python нет lock-файла, поэтому версии зависимостей второго уровня (Starlette, aiohttp, pydantic) зависят от дня сборки. Мнение: закрепить их при обновлении.
- В `requirements.txt` есть `openai>=1.50.0` и `google-cloud-speech>=2.37.0`, но ни один `*.py` их не импортирует (поиск 2026-12-17). Голос — только SpeechKit.

## 4. ИИ-модели и API

| Модель / API | Зачем | Цена | Ограничения | Источник |
|---|---|---|---|---|
| Claude Haiku 4.5, `claude-haiku-4-5-20251001` (сейчас) | разбор текста и голоса, аналитика, пульс, чтение фото, ИИ-чат | $1 / $5 за 1 млн входных / выходных токенов; Batch API — вдвое дешевле | контекст — 200 тыс. токенов, ответ — до 64 тыс. Статус Active, снятие — «не раньше 15.10.2026», и эта дата прошла. О снятии предупреждают минимум за 60 дней; после снятия запросы получают ошибку 404 | [deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations), [pricing](https://platform.claude.com/docs/en/about-claude/pricing), [models](https://platform.claude.com/docs/en/about-claude/models/overview) |
| Claude Haiku 5.5, `claude-haiku-5-5` (кандидат) | по документации — для классификации, извлечения данных и маршрутизации, то есть и для разбора операций | $0.10 / $0.50 за запрос до 100 тыс. токенов, $0.50 / $2.50 — сверх этого | Рассуждение включено по умолчанию (effort `medium`), и его токены входят в `max_tokens`: при малом `max_tokens` ответ может кончиться без текста. На тот же текст токенов примерно на 30% больше. Блоки ответа выбирать по `type`, а не по номеру. Предзаполнение ответа (prefill) запрещено. Нужно обрабатывать `stop_reason: "refusal"`. Картинки — примерно в 2,5 раза больше токенов. Снятие — не раньше 07.10.2027 | [models](https://platform.claude.com/docs/en/about-claude/models/overview), [pricing](https://platform.claude.com/docs/en/about-claude/pricing), [migration guide](https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide), [deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations) |
| Yandex SpeechKit (голос) | распознавание `uz-UZ` и `ru-RU` | $0.0013327867 за 15 секунд синхронного распознавания (клиенты Yandex.Cloud LLC платят в рублях); бот распознаёт каждое голосовое дважды | определение языка — только в API v3 | [языки](https://aistudio.yandex.ru/docs/en/speechkit/stt/models), [цены](https://aistudio.yandex.ru/docs/en/speechkit/pricing) |

- Код. `max_tokens` в пяти вызовах — от 256 (`core/ai/pulse.py`) до 1500 (`api/routers/ai_chat.py`); `temperature` нигде не задан.

**Мнение.** На срок пилота модель не меняем: даже если снятие объявят сегодня, 60 дней с запасом перекроют сдачу 27.12. Переход на Haiku 5.5 удешевит ИИ за токен, но потребует правки всех пяти функций и обновления SDK. Его лучше сделать после пилота, вместе с выносом имени модели в настройку.

## 5. Рекомендация (мнение)

| Вопрос | Рекомендация | Главный источник |
|---|---|---|
| Модель «одной правды» | документ долга + платежи: `debts` остаётся, платежи — строки `transactions` с новой колонкой `debt_id`; все каналы пишут через одну функцию | PostgreSQL `ALTER TABLE` (колонка добавляется без перезаписи таблицы); Debt Tracker, Splitwise API |
| Старые записи | отдельный идемпотентный скрипт: пробный режим по умолчанию, метка для отката, проверка на вымышленной базе; схема — тем же `ALTER … IF NOT EXISTS` | Alembic cookbook: данные — отдельно от миграций схемы |
| Возврат голосом и текстом | новые типы в разборе, проверка Pydantic и карточка подтверждения с долгами человека. В пилоте модель и SDK не меняем, имя модели — в одну настройку | Anthropic model deprecations; Pydantic `Literal` |
| Валюты | итоги раздельно по валютам; в API — `Literal["UZS", "USD", "RUB"]` | Splitwise (справка и API) |
| Экран «Дать / Взять» | кнопки на странице; внутри Telegram, если клиент поддерживает, — его главная кнопка, «Назад» и вибрация | Telegram Mini Apps |
| Тесты | PostgreSQL для тестов с базой; бот — через `feed_update`. С1–С5 — Playwright против настоящего API, шаги считает обёртка, снимки — на `v0.9.0` и на ветке пилота | SQLite `ALTER TABLE`; Playwright; aiogram |
| Лендинг | демо-сборка Vite + MSW на вымышленных данных; первым делом проверить подкаталог Pages | GitHub Pages limits; MSW; Vite |
| Стек | текущий; обновления — отдельным этапом после пилота | PyPI, npm |
| Магазины (будущее) | решить после интенсива: Expo — оба магазина, PWA + TWA — быстрее для Android | Apple 4.2; Expo EAS; Chrome TWA |

**Что не удалось проверить:**
- Click, Payme, Uzum внутри самих приложений: проверены только официальные страницы, сайты payme.uz и uzum.uz не открылись.
- Wallet и Money Lover: справка отдала ошибку 403.
- Settle Up: о валютах известно только из отзыва.
- Работает ли MSW на GitHub Pages в подкаталоге и подходит ли там относительный `base: './'`.
- Работает ли «Joining a Session into an External Transaction» с `AsyncSession`.
- Есть ли `output_config` в SDK `anthropic` 0.40.0.
- Поддерживает ли SpeechKit v1 (а не v3) те же коды языков: страница не делит языки по версиям API.
- Цены EAS (Expo) и загрузка TWA в Play Console.
- Расхождение: в changelog Bot API последняя версия — 10.5 (22.11.2026), а страница Mini Apps называет 10.1.

## Поисковые запросы
Большинство страниц открывалось по прямому адресу официальной документации. Запросы в поиск (дословно):
- Money Lover debt loan tracking help center
- Splitwise multiple currencies balances support
- Splitwise support "multiple currencies" group balances separate currencies
- Telegram bot track debts who owes whom repository
- Wallet by BudgetBakers debts record loan partial repayment help
- Wallet by BudgetBakers debts feature currencies overview
- Settle Up help multiple currencies group balance
- Tricount help center multiple currencies balance settle
- Click Uzbekistan app qarz "qarz" P2P перевод долг приложение click.uz
- Click SuperApp Uzbekistan App Store description features
- Payme Uzbekistan app features request money split bill debt
- Uzum Bank app Uzum Nasiya features p2p transfer split bill debt tracking
- SQLAlchemy sqlite "does *not* support Decimal objects natively" Numeric
- testcontainers-python PostgresContainer docs requirements Docker
- aiogram 3 testing MockedBot tests github aiogram/aiogram tests/mocked_bot.py
- docs.telegram-mini-apps.com @telegram-apps/sdk-react installation

## Источники
Все — проверено 2026-12-17.

**Похожие продукты**
- [Splitwise — App Store](https://apps.apple.com/us/app/splitwise/id458023433) — проверено 2026-12-17
- [Splitwise — несколько валют](https://kb.splitwise.com/balances-and-expenses/how-can-i-manage-a-friendship-or-group-with-multiple-currencies) — проверено 2026-12-17
- [Splitwise — API](https://dev.splitwise.com/) — проверено 2026-12-17
- [Tricount — несколько валют](https://tricount.com/expense-tracker-features/multi-currency-support) — проверено 2026-12-17
- [Settle Up — App Store](https://apps.apple.com/app/id737534985) — проверено 2026-12-17
- [Debt Tracker: Who Owes Me? — App Store](https://apps.apple.com/app/id1632402707) — проверено 2026-12-17
- [My Debts Manager — App Store](https://apps.apple.com/app/id692810052) — проверено 2026-12-17
- [MoneyWallet — долги](https://edmaxprime.github.io/moneywallet/user-guide/debts) — проверено 2026-12-17
- [Mr Debts — README](https://github.com/Lloople/bot-mr-debts) — проверено 2026-12-17
- [Wallet by BudgetBakers — долги](https://support.budgetbakers.com/hc/en-us/articles/7149520322706-Setting-up-Debts-and-Loans) — 403, только сниппет, проверено 2026-12-17
- [Money Lover — долги](https://moneylover.zendesk.com/hc/en-us/articles/36403994024345) — 403, только сниппет, проверено 2026-12-17
- [Click — App Store](https://apps.apple.com/us/app/click-superapp-wallet-payments/id768132591) — проверено 2026-12-17
- [Click — FAQ](https://click.uz/en/faq) — проверено 2026-12-17
- [Payme — App Store](https://apps.apple.com/us/app/payme-%D0%BF%D0%B5%D1%80%D0%B5%D0%B2%D0%BE%D0%B4%D1%8B-%D0%B8-%D0%BF%D0%BB%D0%B0%D1%82%D0%B5%D0%B6%D0%B8/id1093525667) — проверено 2026-12-17
- [Uzum Bank — карта](https://uzumbank.uz/en/card/) — проверено 2026-12-17
- [Uzum Nasiya — App Store](https://apps.apple.com/us/app/uzum-nasiya-muddatli-tolov/id1579281935) — только сниппет, проверено 2026-12-17

**ИИ и голос**
- [Anthropic — Model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations) — проверено 2026-12-17
- [Anthropic — Pricing](https://platform.claude.com/docs/en/about-claude/pricing) — проверено 2026-12-17
- [Anthropic — Models overview](https://platform.claude.com/docs/en/about-claude/models/overview) — проверено 2026-12-17
- [Anthropic — Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) — проверено 2026-12-17
- [Anthropic — Migrating to Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide) — проверено 2026-12-17
- [Yandex SpeechKit — языки распознавания](https://aistudio.yandex.ru/docs/en/speechkit/stt/models) — проверено 2026-12-17
- [Yandex SpeechKit — цены](https://aistudio.yandex.ru/docs/en/speechkit/pricing) — проверено 2026-12-17

**База, проверка данных, тесты**
- [PostgreSQL — ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html) — проверено 2026-12-17
- [SQLite — ALTER TABLE](https://www.sqlite.org/lang_altertable.html) — проверено 2026-12-17
- [Alembic — Cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html) — проверено 2026-12-17
- [Alembic — Offline mode](https://alembic.sqlalchemy.org/en/latest/offline.html) — проверено 2026-12-17
- [SQLAlchemy — Transactions and Connection Management](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html) — проверено 2026-12-17
- [Pydantic — Standard library types](https://pydantic.dev/docs/validation/latest/api/pydantic/standard_library_types/) — проверено 2026-12-17
- [FastAPI — Async Tests](https://fastapi.tiangolo.com/advanced/async-tests/) — проверено 2026-12-17
- [FastAPI — Testing Dependencies with Overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/) — проверено 2026-12-17
- [testcontainers-python](https://testcontainers-python.readthedocs.io/en/latest/) — проверено 2026-12-17
- [GitHub Docs — PostgreSQL service containers](https://docs.github.com/en/actions/using-containerized-services/creating-postgresql-service-containers) — проверено 2026-12-17
- [aiogram — Dispatcher](https://docs.aiogram.dev/en/latest/dispatcher/dispatcher.html) — проверено 2026-12-17
- [aiogram — Testing](https://docs.aiogram.dev/en/latest/dispatcher/testing.html) — проверено 2026-12-17
- [aiogram — Changelog](https://docs.aiogram.dev/en/latest/changelog.html) — проверено 2026-12-17
- [Vitest — Getting Started](https://vitest.dev/guide/) — проверено 2026-12-17
- [React Testing Library](https://testing-library.com/docs/react-testing-library/intro/) — проверено 2026-12-17
- [Playwright — Mock APIs](https://playwright.dev/docs/mock) — проверено 2026-12-17
- [Playwright — Screenshots](https://playwright.dev/docs/screenshots) — проверено 2026-12-17
- [Playwright — Visual comparisons](https://playwright.dev/docs/test-snapshots) — проверено 2026-12-17
- [Playwright — Page.addInitScript](https://playwright.dev/docs/api/class-page#page-add-init-script) — проверено 2026-12-17
- [Playwright — Emulation](https://playwright.dev/docs/emulation) — проверено 2026-12-17

**Mini App, лендинг, магазины**
- [Telegram — Mini Apps](https://core.telegram.org/bots/webapps) — проверено 2026-12-17
- [Telegram — Bot API changelog](https://core.telegram.org/bots/api-changelog) — проверено 2026-12-17
- [npm — @twa-dev/sdk](https://registry.npmjs.org/@twa-dev/sdk) — проверено 2026-12-17
- [npm — @telegram-apps/sdk-react](https://registry.npmjs.org/@telegram-apps/sdk-react/latest) — проверено 2026-12-17
- [GitHub Docs — GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) — проверено 2026-12-17
- [GitHub Docs — HTTPS для GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/securing-your-github-pages-site-with-https) — проверено 2026-12-17
- [Vite — Deploying a Static Site](https://vite.dev/guide/static-deploy) — проверено 2026-12-17
- [Vite — Env Variables and Modes](https://vite.dev/guide/env-and-mode) — проверено 2026-12-17
- [MSW — Browser integration](https://mswjs.io/docs/integrations/browser) — проверено 2026-12-17
- [Apple — App Store Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) — проверено 2026-12-17
- [Apple Developer Program](https://developer.apple.com/programs/whats-included/) — проверено 2026-12-17
- [Google Play Console — регистрация разработчика](https://support.google.com/googleplay/android-developer/answer/6112435) — проверено 2026-12-17
- [Chrome — Trusted Web Activity](https://developer.chrome.com/docs/android/trusted-web-activity/overview) — проверено 2026-12-17
- [Chrome — TWA quick start (Bubblewrap)](https://developer.chrome.com/docs/android/trusted-web-activity/quick-start) — проверено 2026-12-17
- [WebKit — Web Push for Web Apps on iOS and iPadOS](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) — проверено 2026-12-17
- [Expo — EAS Build](https://docs.expo.dev/build/introduction/) — проверено 2026-12-17
- [Expo — EAS Submit](https://docs.expo.dev/submit/introduction/) — проверено 2026-12-17
- [Expo — Web](https://docs.expo.dev/workflow/web/) — проверено 2026-12-17

**Версии**
- [PyPI](https://pypi.org/) — версии и даты выпуска через `https://pypi.org/pypi/<пакет>/json`, проверено 2026-12-17
- [npm](https://www.npmjs.com/) — последние версии через `https://registry.npmjs.org/<пакет>/latest`, проверено 2026-12-17
