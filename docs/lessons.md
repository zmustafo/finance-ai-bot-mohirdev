# Lessons

One line per mistake that was corrected or gotcha that was found, plus the rule
that prevents it next time. Newest first.

<!--
- YYYY-MM-DD — <what happened> → Rule: <what we do from now on>
  e.g. 2026-12-20 — Deploy failed because .env was missing on the server → Rule: every new env var goes into .env.example in the same commit.
-->

- 2026-12-17 — Хук журнала писал в `ai-log/raw/` отчёты субагентов как промпты: Claude Code присылает итоговый отчёт субагента и уведомление о фоновой задаче в том же поле `prompt`, что и промпт, а очередь склеивает их с промптом в одну запись (отчёты 01:22:51 и 02:24:05 попали в raw) → Rule: хук вырезает служебные блоки по тегам в начале строки (`<agent-message>` со строкой `[Subagent hand-back]`, `<task-notification>`); новый вид служебного сообщения — сначала тест в `scripts/test_log_prompt.py`, потом правка хука; субагент с чувствительными находками всё равно сдаёт отчёт файлом вне репо.
- 2026-12-17 — Хук журнала на Windows читал stdin в cp1251: русский промпт ложился кракозябрами, промпт с «И» терялся; в raw-лог попал локальный путь с именем пользователя, а первая версия очистки пропускала имена переменных строчными и на 100 КБ вида `KEY_KEY_…` работала 26 с → Rule: хуки читают stdin байтами, сами декодируют UTF-8 и проверяются при `PYTHONUTF8=0`; новый вид личных данных — сначала правило и тест в `scripts/log_redact.py`, потом коммит журнала; правила очистки проверяет независимое ревью, длинные повторы — в тесте на скорость.
