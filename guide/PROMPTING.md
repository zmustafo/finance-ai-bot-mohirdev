# Yaxshi prompt qanday yoziladi

AI har bir promptingizni 4 mezon bo'yicha 1–5 ball bilan baholaydi:

| Mezon | Savol | Yomon | Yaxshi |
|---|---|---|---|
| **Aniqlik** (Clarity) | Nima so'ralyapti? Bitta vazifami? | "sahifani yaxshila" | "Bosh sahifadagi do'konlar ro'yxatini kartochka ko'rinishiga o'tkaz" |
| **Kontekst** (Context) | Qaysi fayl, qanday xato, buyurtmachi nima degan? | "xato chiqyapti" | "`src/api/shops.ts`, xato matni: ..., brauzer: Safari" |
| **Maqsad** (Goal) | "Tayyor" qanday ko'rinadi? | — | "Mobilda 1 ustun, kompyuterda 3 ustun bo'lsin" |
| **Cheklovlar** (Constraints) | Nima mumkin emas? Stack, uslub, muddat | — | "Yangi kutubxona qo'shma, Tailwind ishlat, API ni o'zgartirma" |

## Shablon
```text
[Kontekst] Hozir Stage 3 dayman. <fayl/sahifa>. <nima bo'lyapti>.
[Vazifa] <aniq bitta ish>.
[Tayyor mezoni] <qanday bo'lsa yaxshi>.
[Cheklovlar] <nima qilmaslik kerak>.
[O'rganish] Qaroringni tushuntir / muqobilini ayt.
```

## Odatlar
- Bitta promptda bitta vazifa. Katta ishni bo'laklang.
- Xato matnini to'liq qo'ying, "ishlamayapti" demang.
- AI dan avval **reja** so'rang, keyin kod.
- "Nega?" deb so'rash — eng foydali prompt.
- Har kuni oxirida `baho` yozing va ertangi bitta maslahatni bajaring.
