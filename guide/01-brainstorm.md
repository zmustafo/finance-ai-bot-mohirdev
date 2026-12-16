# Faza 1 — Brainstorm

**Maqsad:** loyihani to'liq tushunish. Kod yozilmaydi.
**Natija:** `docs/brainstorm/*.md`, `docs/OPEN_QUESTIONS.md`, `docs/PRD.md` (1-versiya).

## Nega bu faza muhim?
Ko'pchilik AI ga ikkita skrinshot tashlab "shuni qurib ber" deydi. Natija: ishlaydigan, lekin
hech kimga kerak bo'lmagan narsa. Yaxshi dasturchi avval **muammoni** tushunadi.

## Qanday qilinadi

1. **Materiallarni yig'ing.** O'z loyihangiz bo'lsa: g'oya, referens saytlar, eskizlar.
   Buyurtmachi uchun bo'lsa: uning so'zlari (ovozli xabar, yozishmalar, uchrashuv yozuvlari).
   Mall portal topshirig'ida hammasi `projects/mall-portal/inputs/` da.
2. **Ovozli rejimda gaplashing.** ChatGPT, Claude yoki Gemini ilovasida voice mode yoqing va
   loyihani do'stingizga tushuntirgandek gapiring: kimlar uchun, nima muammo, nima kutilyapti.
   Uzun gapirishdan qo'rqmang. Keyin suhbat matnini `docs/brainstorm/` ga saqlang.
3. **AI sizga savol bersin.** Coding agentga yozing:
   ```text
   docs/brainstorm/ va projects/mall-portal/inputs/ ni o'qi. Men bu loyihani tushunishim kerak.
   Menga 5 tadan savol ber: foydalanuvchilar, maqsad, asosiy funksiyalar, cheklovlar.
   Buyurtmachi javob berishi kerak bo'lgan savollarni OPEN_QUESTIONS.md ga yoz.
   ```
4. **Javob bering, aniqlashtiring, qo'shing.** Bir necha aylana davom eting.
5. **PRD so'rang:**
   ```text
   Muhokamamiz asosida docs/PRD.md ning 1-versiyasini to'ldir. Texnik stack hali yozilmasin.
   Taxminlarni ASSUMPTION deb belgilang.
   ```
6. `saqla` deb yozing va commit qiling: `docs: brainstorm notes and PRD v0.1`.

## Buyurtmachi uchun ishlaganda
- Buyurtmachi o'rniga qaror qabul qilmang. Bilmagan narsangiz → `OPEN_QUESTIONS.md`.
- Mall topshirig'ida buyurtmachiga savol bera olmaysiz, shuning uchun eng muhim savollarga
  **o'zingiz asosli taxmin** qiling va uni PRD da ASSUMPTION deb yozing. Bu ham baholanadi.

## Keyingi faza
Brainstorm natijasini **research** bilan mustahkamlang: [02-research.md](02-research.md).

## Tekshiruv ro'yxati
- [ ] Kamida bitta brainstorm xulosasi `docs/brainstorm/` da
- [ ] `OPEN_QUESTIONS.md` da kamida 5 ta savol
- [ ] `PRD.md`: muammo, foydalanuvchilar, asosiy funksiyalar, doiradan tashqari narsalar
