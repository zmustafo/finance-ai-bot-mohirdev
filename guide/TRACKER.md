# Loyiha trekeri (project tracker)

README, VERSION, CHANGELOG, TODOS — bular oddiy `.md` fayllar. Treker ularni **bitta chiroyli sahifaga** yig'adi:
joriy versiya, chiqarilgan versiyalar, oxirgi o'zgarishlar, ochiq vazifalar, siz yoki buyurtmachi hal qilishi kerak
bo'lgan qarorlar va loyiha xarajati. Istalgan payt ochib, loyiha qayerda turganini bir qarashda ko'rasiz.

## Qanday yaratiladi
Claude ilovasida (claude.ai) **artifact** sifatida yoki coding agentda HTML sahifa sifatida. Repodagi
fayllarni bering (GitHub ulangan bo'lsa, repo havolasini) va shu promptni yuboring:

```text
Shu repo fayllari asosida loyiha trekeri yarat (bitta sahifa, HTML artifact):
README.md, VERSION, CHANGELOG.md, TODOS.md, docs/OPEN_QUESTIONS.md, ai-log/COSTS.md.

Sahifada:
1. Sarlavha: loyiha nomi, bir jumlada nima ekani, joriy versiya, boshlangan sana, oxirgi release, repo havolasi.
2. Holat qatori (5 ta raqam): joriy versiya, releaselar soni, ochiq vazifalar, kutilayotgan qarorlar
   (buyurtmachi / men), bajarilgan vazifalar.
3. Chapda: CHANGELOG dan versiyalar timeline'i (eng yangisi tepada), har birida Added/Changed/Fixed soni,
   bosganda ochiladi.
4. O'ngda: TODOS.md dan "Now" va ochiq vazifalar; ostida OPEN_QUESTIONS dan kutilayotgan qarorlar,
   kimga tegishli ekani bilan.
5. Pastda: COSTS.md dan jami vaqt, tokenlar va narx, sessiyalar bo'yicha kichik jadval.
Minimalistik dizayn, yorug' va qorong'i rejim, telefonda ham ishlasin.
Faqat shu fayllardagi ma'lumotni ko'rsat, hech narsa o'ylab topma.
```

Har release dan keyin: "Trekerni yangi fayllar bilan yangila" deb yozing.

> Treker maxfiy ma'lumot ko'rsatmasin: parollar, kalitlar, buyurtmachining shaxsiy ma'lumotlari yo'q.
