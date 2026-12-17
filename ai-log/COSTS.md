# Xarajatlar (Costs)

> Har sessiya oxirida AI bitta qator qo'shadi. Oxirida loyiha qancha vaqt va pulga tushganini bilasiz:
> buyurtmachi ham, ish beruvchi ham aynan shuni so'raydi.
> Tokenlar va narx vositadan olinadi (Claude Code: `/cost` yoki `/usage`, Codex: `/status`, Gemini CLI: `/stats`).
> Noma'lum bo'lsa `unknown` yoziladi, hech qachon o'ylab topilmaydi.

| Sana | Vosita / model | Faza | Vaqt (soat) | Tokenlar (in / out) | Narx ($) | Izoh |
|---|---|---|---|---|---|---|
| 2026-12-17 | Claude Code: claude-opus-5-5 (1 970 сообщений), claude-sonnet-5-5 (95), claude-haiku-5-5 (16) | 0–4 | 16.2 | 546 401 455 / 6 023 027 | отдельной оплаты нет (подписка) | часы — активное время по журналу основной сессии Claude Code: 21 ход — от сообщения разработчика до последнего ответа агента перед следующим; время субагентов уже внутри ходов и второй раз не считается; посчитано 17.12 в 23:06; по меткам журнала промптов 00:12–22:26 — 22.2 ч, перерывы не вычтены; токены — из журналов сессий Claude Code этого репо, а не `/cost`: каждое сообщение ассистента один раз по `message.id`; из in 529 965 875 (97.0 %) — чтение кэша; субагенты — 19.3 % от in + out; сжатие контекста (43 вызова: in 13 726 800 / out 627 832) не вошло; посчитано 17.12 в 22:37; ставка часа — не указана |
| 2026-12-17 | Claude Code: сессия-помощник (помощник владельца) и проверяющие сессии | 0–4 | не посчитано (unknown) | не посчитано (unknown) | отдельной оплаты нет (подписка) | черновики промптов по словам разработчика и их проверка; журналы этих сессий — не в журналах этого репо |

**Jami:** 16.2 soat · 552 424 482 token (in 546 401 455 / out 6 023 027) · отдельной оплаты нет (подписка); работа помощника — не посчитано (unknown)
