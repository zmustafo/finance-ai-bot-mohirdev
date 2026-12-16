# Faza 4 — Qurish

**Maqsad:** loyihani bosqichma-bosqich qurish va **har qadamni tushunish**.
**Natija:** ishlaydigan kod, testlar, `CHANGELOG.md`, `v0.x.0` teglari, to'lib borayotgan `LEARNING.md`.

## Chatbotdan coding agentga
Brainstorm va rejalashtirishni chat ilovada qilish mumkin, lekin kod uchun **coding agent** kerak:
Claude → **Claude Code**, ChatGPT → **Codex**, Gemini → **Antigravity / Gemini CLI**.
Agent fayllaringizni o'qiydi, kod yozadi, buyruqlarni ishga tushiradi va hujjatlarni yangilaydi.

## Har bir stage tsikli
1. `keyingi` → AI stage maqsadi va vazifalarini aytadi. Tasdiqlang yoki o'zgartiring.
2. Kichik qadamlar bilan ishlang. Har qadamdan keyin ishga tushirib ko'ring.
3. **"Nega?" deb so'rang.** AI SQLite ni tanladimi? Nega PostgreSQL emas? Nega bu papka tuzilmasi?
   AI tushuntiradi va `LEARNING.md` ga yozadi. Tushunmaguncha davom etmang.
4. `tushuntir` — oxirgi o'zgarishni qadamma-qadam tushuntirish.
5. **Kichik commitlar:** har kichik ishlaydigan qadamdan keyin commit (`feat: ...`, `fix: ...`, `test: ...`). Yarim loyiha bitta commitda bo'lmasin: buzilsa, bir qadam orqaga qaytasiz. Batafsil: [GITHUB.md](GITHUB.md).
6. Stage tugaganda (release): AI `VERSION` ni oshiradi, `CHANGELOG.md` ga yozadi, `TODOS.md` ni yangilaydi va `python3 scripts/docs_check.py` ni ishga tushiradi. Keyin: `git tag -a v0.1.0 -m "..." && git push --tags`.
7. Haftada bir-ikki marta: `baho` va `savol`.

## Yaxshi va yomon prompt
| ❌ | ✅ |
|---|---|
| `login qilib ber` | `Stage 2: admin login. Email+parol, parol hash bilan saqlansin. Faqat /admin sahifalari himoyalansin. Test yoz. Qaysi kutubxonani tanlasang, nega ekanini tushuntir.` |
| `ishlamayapti` | `/shops sahifasi 500 qaytaryapti. Terminaldagi xato: <xato matni>. Kecha kategoriya qo'shgandan keyin boshlandi. Avval sababini tushuntir, keyin tuzat.` |

Batafsil: [PROMPTING.md](PROMPTING.md).

## Xavfsizlik va professional qoidalar
- API kalitlar va parollar faqat `.env` da. `.env` ni hech qachon commit qilmang. `VITE_`, `NEXT_PUBLIC_` kabi o'zgaruvchilar brauzerga chiqadi: ularga sir qo'ymang.
- Login, ro'yxatdan o'tish, kontakt forma kabi har bir ochiq formada **rate limiting** bo'lsin.
- Auth yoki to'lov kodini chiqarishdan oldin uni **boshqa sessiya yoki boshqa vosita** bilan ko'rib chiqtiring (independent review).
- AI "tayyor" desa, ishonmang: ishga tushirib, natijani ko'ring.
- Xato tuzatilganda `docs/lessons.md` ga bir qator: nima bo'ldi va endi qanday qoida.
- AI yozgan kodni o'qing: mavjud bo'lmagan funksiyalar, xato logika, xavfsizlik teshiklari bo'lishi mumkin.
