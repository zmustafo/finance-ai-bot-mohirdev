# Ochiq savollar va kutilayotgan qarorlar

> Loyiha to'xtab qolmasligi uchun AI ba'zan biror narsani **taxmin qiladi**. Bu taxminlar yo'qolmasligi kerak:
> har biri shu yerga yoziladi, kim hal qilishi kerakligi bilan — **buyurtmachi** (stakeholder) yoki **dasturchi** (siz).
> Qaror qabul qilingach: holat `hal qilindi`, javob yoziladi va qaror `decisions.md` ga ko'chiriladi.

| # | Savol | Kim hal qiladi | Hozircha nima taxmin qilindi | Nega muhim | Holat | Javob |
|---|---|---|---|---|---|---|
| 1 | Имя ИИ-модели `claude-haiku-4-5-20251001` зашито в пяти местах (`core/ai/analytics.py:31`, `core/ai/parser.py:230`, `core/ai/pulse.py:132`, `core/ai/vision.py:42`, `api/routers/ai_chat.py:57`): вынести его в настройки и проверить, что модель ещё доступна? | разработчик | при переносе код не меняем; считаем, что модель доступна (не проверено) | если модель снимут с поддержки, перестанут работать разбор сообщений, аналитика, пульс, чтение фото и ИИ-чат, а чинить придётся в пяти файлах | ochiq | |
