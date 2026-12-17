## Now
Фаза 4 (Build): этап 1 «Одна правда» (0.10.0) ждёт «да» владельца на установку пакетов и PostgreSQL — вопросы № 18 и 9 в `docs/OPEN_QUESTIONS.md`.
План — 4 этапа примерно на 5 календарных дней, 17–21.12 (`docs/STAGES.md`), а не 3 дня варианта 3; точка отката на вариант 2 — конец 18.12.
Срок сдачи — 27.12.2026, 23:59 по Ташкенту; на фазы 5–6 остаётся 6 дней, 22–27.12.

## Open
- [ ] этап 1: окружение — Python 3.11, пакеты `requirements.txt`, pytest, PostgreSQL 16 (после «да», вопрос № 18)
- [ ] этап 1: тестовая база с вымышленными данными — `tests/conftest.py`
- [ ] этап 1: колонка `transactions.debt_id` в модели и при старте API (F1)
- [ ] этап 1: сервис `core/services/debts.py` — запись, возвраты, итоги по валютам (F1, F5, F13)
- [ ] этап 1: скрипт переноса старых записей `db/migrate_old_debts.py` (F2)
- [ ] этап 1: тесты «одной правды», порядка погашения, валют и переноса
- [ ] этап 1: выпуск 0.10.0 — VERSION, CHANGELOG, `docs_check.py`, тег `v0.10.0`
- [ ] остальные разделы по образцу пилота (после интенсива)
- [ ] ИИ-финансист (после интенсива)

## Phases
- [ ] 4. Build: stage by stage, VERSION + CHANGELOG + git tag per stage
- [ ] 5. Ship: лендинг на GitHub Pages и видео на 40 секунд (живая ссылка — лендинг, а не работающий бот); docs/DEPLOY.md с шагами отката
- [ ] 6. Reflect: PORTFOLIO.md, ai-log/PROGRESS.md

## Done
- [x] Fork the template (0.0.0)
- [x] Choose a project: Finance AI Bot — свой проект, brownfield (0.0.0)
- [x] Защита ai-log: хуки читают и пишут UTF-8, журнал промптов чистится от секретов и личных данных (0.0.0)
- [x] raw-лог 17.12: служебная строка с локальным путём очищена, файл в git (0.0.0)
- [x] Импорт кода базы v0.9.0: 161 файл байт в байт, `.gitignore` и `.env.example` объединены с шаблонными (0.9.0)
- [x] Phase 1 (Brainstorm): пилот «Долги» — `docs/brainstorm/01-dolgi.md`, `docs/PRD.md` 0.1, вопросы владельцу в `docs/OPEN_QUESTIONS.md` (0.9.0)
- [x] Phase 2 (Research): пилот «Долги» — `docs/RESEARCH.md`, итог проверки ИИ-модели и вопросы № 9–11 в `docs/OPEN_QUESTIONS.md` (0.9.0)
- [x] Phase 3, прототип экрана «Долги»: `docs/design/dolgi-prototype.html`, README папки и 10 скриншотов; решение о токенах в `docs/decisions.md`, вопросы № 12–17 (0.9.0)
- [x] Phase 3 (Planning): PRD 0.2, `docs/ARCHITECTURE.md`, `docs/STAGES.md`, 7 решений в `docs/decisions.md`, вопросы № 18–20 в `docs/OPEN_QUESTIONS.md` (0.9.0)
- [x] Хук журнала — правки по независимой проверке: блоки узнаются по точному формату, на месте вырезанного — строка `[service block not saved: N lines]`, при сомнении — заглушка, фильтр только для `claude-code` (0.9.0)
