# Faza 3 — Rejalashtirish

**Maqsad:** *qanday* qurishni hal qilish.
**Natija:** batafsil `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/STAGES.md`, `docs/decisions.md`, yangi `README.md` (`docs/README_TEMPLATE.md` bo'yicha).

## Nimalarni muhokama qilasiz
- Kim ishlatadi va qancha odam? (10 ta admin va 10 000 ta mehmon — har xil yechim)
- Qaysi stack? Frontend, backend, database, hosting, auth.
- Qanday sahifalar va ma'lumotlar bor?
- Byudjet va muddat (bepul hosting? 2 hafta?).

## Qanday qilinadi
1. `docs/RESEARCH.md` asosida ishlang. Stackni bilsangiz, ayting. Bilmasangiz, AI taklif qilsin:
   ```text
   PRD ni o'qi. Menga 2–3 ta stack variantini jadvalda solishtir: afzalligi, kamchiligi,
   o'rganish qiyinligi, bepul hosting. Men frontendni bilaman, backend va database ni o'rganmoqchiman.
   Tavsiyangni ayt va nega ekanini tushuntir.
   ```
2. **Siz qaror qilasiz.** Har bir muhim qaror `docs/decisions.md` ga yoziladi: nega (Why), nima rad etildi (Rejected), qachon qayta ko'rib chiqish kerak (Revisit when).
3. AI `ARCHITECTURE.md` va `STAGES.md` ni tuzsin. Har bir stage 1–3 kunlik, aniq "tayyor" mezoni bilan.
4. Tushunmagan har bir so'zni so'rang. AI uni `ai-log/LEARNING.md` ga yozadi.
5. Commit: `docs: architecture, stages and decisions`.

## Bilim bo'shlig'ini tanlang
Bu loyihada nimani **yangi** o'rganmoqchisiz? Frontendchi bo'lsangiz — backend va database.
Backendchi bo'lsangiz — dizayn va frontend. Buni stack tanlashda hisobga oling.

## Tekshiruv ro'yxati
- [ ] Stack tanlandi va `decisions.md` da kamida 3 ta qaror
- [ ] `STAGES.md` da 3–6 ta bosqich, har birida versiya raqami
- [ ] `README.md` endi sizning loyihangiz haqida
