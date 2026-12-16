# AI davrida birinchi ishga: end-to-end loyiha shabloni

> Bu shablonning asl qo'llanmasi. Loyiha boshlangach, asosiy `README.md` sizning loyihangiz haqida bo'ladi.

> Mohirdev · Junior intensiv · 2026-yil 13-dekabr

Bu repo — sizning **birinchi to'liq (end-to-end) portfolio loyihangiz** uchun tayyor ish joyi.
Uni fork qilasiz, o'zingiz yoqtirgan AI vosita bilan ochasiz (Claude Code, Codex,
Antigravity yoki Gemini CLI) va loyihani brainstormdan deploygacha olib borasiz.

AI bu yerda shunchaki kod yozmaydi. U **mentor** sifatida ishlaydi:

| Nima qiladi | Qayerda ko'rinadi |
|---|---|
| 📝 Har bir promptingizni saqlaydi | `ai-log/raw/` (avtomatik) va `ai-log/sessions/` |
| ⭐ Promptlaringizni 1–5 ballga baholaydi va yaxshiroq variantini ko'rsatadi | `ai-log/sessions/` |
| 🧠 O'zi qilgan texnik qarorlarni tushuntiradi va siz o'rgangan narsalarni yozib boradi | `ai-log/LEARNING.md` |
| ❓ Vaqti-vaqti bilan bilimingizni tekshiradi | `savol` buyrug'i |
| ⏳ AI taxmin qilgan va sizni yoki buyurtmachini kutayotgan qarorlarni kuzatadi | `docs/OPEN_QUESTIONS.md` |
| 💰 Har sessiya vaqti, tokenlari va narxini yozadi | `ai-log/COSTS.md` |
| 📚 Loyihani to'g'ri hujjatlashtiradi: versiyalar, changelog, qarorlar | `docs/`, `VERSION`, `CHANGELOG.md`, `TODOS.md` |
| 🧭 Loyihani fazalar bo'yicha olib boradi va oldinga sakrashga yo'l qo'ymaydi | `TODOS.md` (`## Now`, `## Phases`) |
| 🔒 Kodga API kalit yoki parol yozilishini to'xtatadi | `scripts/security_check.py` hook |

## Nega bunday?

AI davrida "men React bilaman" yetarli emas. Ish beruvchi ko'rmoqchi:

1. **Loyihani boshidan oxirigacha olib bora olasizmi?** Muammoni tushunish → reja → qurish → deploy.
2. **Hammasi hujjatlashtirilganmi?** README, PRD, qarorlar, changelog, versiyalar.
3. **AI ni to'g'ri ishlata olasizmi?** "Menga shuni qurib ber" (vibe coding) emas, balki aniq, kontekstli promptlar.
4. **Nimani o'rgandingiz?** AI sizga backend, database, deploy qilib berganda, siz uni tushundingizmi?

Bu shablon aynan shularni isbotlaydigan izlarni (prompts, qarorlar, learning log) avtomatik qoldiradi.

---

## Boshlash (10 daqiqa)

### 1. Fork qiling
Yuqoridagi **Use this template** → **Create a new repository** tugmasini bosing (yoki **Fork**).
Repo nomini loyihangizga moslang, masalan `mall-portal`. **Public** qiling, ish beruvchilar ko'rishi uchun.

### 2. Kompyuteringizga oling
```bash
git clone https://github.com/<sizning-username>/<repo-nomi>.git
cd <repo-nomi>
```

### 3. AI vositangizni shu papkada oching

| Vosita | Qanday ochiladi | Qoidalarni qayerdan o'qiydi | Promptlar avtomatik saqlanadimi? |
|---|---|---|---|
| **Claude Code** | `claude` | `CLAUDE.md` → `AGENTS.md` | ✅ `.claude/settings.json` hook |
| **Codex** | `codex` | `AGENTS.md` | ✅ `.codex/hooks.json` (birinchi marta `/hooks` orqali tasdiqlang) |
| **Gemini CLI** | `gemini` | `GEMINI.md` → `AGENTS.md` | ✅ `.gemini/settings.json` (birinchi marta ruxsat so'raydi) |
| **Antigravity** | Papkani oching | `AGENTS.md` | ⚠️ Hook yo'q: AI jurnalga o'zi yozadi (`ai-log/sessions/`) |

Qo'shimcha hooklar: `security_check.py` kodga API kalit yozilishini bloklaydi (Claude Code, Gemini CLI), `docs_check.py` har `git commit` dan keyin hujjatlar formatini tekshiradi (Claude Code, Codex, Gemini CLI). Qo'lda: `python3 scripts/docs_check.py`.

> Hook ishlashi uchun kompyuteringizda **Python 3** bo'lishi kerak (`python3 --version`).
> Vosita "bu loyihaga ishonasizmi / trust" deb so'rasa, **ha** deng: aks holda qoidalar va hooklar ishlamaydi.

### 4. Birinchi xabar
AI ga shunday yozing (o'zbekcha yozishingiz mumkin):

```text
Salom! Men shu shablon bilan yangi loyiha boshlayapman. AGENTS.md ni o'qi,
TODOS.md ni ko'r va Faza 1 (brainstorm) ni boshlaymiz.
Loyiha: projects/mall-portal (savdo markazi uchun onlayn portal).
```

Tekshirish: bir-ikki xabardan keyin `ai-log/raw/` va `ai-log/sessions/` da bugungi sana bilan fayl paydo bo'lishi kerak.

---

## Ish jarayoni: 6 faza

```mermaid
flowchart LR
  A[1. Brainstorm<br/>ovozli suhbat, savollar] --> R[2. Research<br/>o'xshash loyihalar, vositalar, stack]
  R --> B[3. Rejalashtirish<br/>stack, arxitektura, bosqichlar]
  B --> C[4. Qurish<br/>bosqichma-bosqich, coding agent bilan]
  C --> D[5. Deploy<br/>jonli havola]
  D --> E[6. Xulosa<br/>portfolio: nimani o'rgandim]
```

| Faza | Siz nima qilasiz | Natija | Qo'llanma |
|---|---|---|---|
| 1. Brainstorm | AI bilan oddiy tilda, imkon bo'lsa ovozli rejimda gaplashasiz; buyurtmachi materiallarini berasiz | `docs/PRD.md` (1-versiya), `docs/OPEN_QUESTIONS.md` | [guide/01-brainstorm.md](01-brainstorm.md) |
| 2. Research | AI bilan o'xshash loyihalarni, vositalarni, modellarni, stackni o'rganasiz: taklif faqat tadqiqotdan keyin | `docs/RESEARCH.md` (manbalar bilan) | [guide/02-research.md](02-research.md) |
| 3. Rejalashtirish | Texnik tomonini muhokama qilasiz: kim ishlatadi, stack, database | Batafsil PRD, `ARCHITECTURE.md`, `STAGES.md`, `decisions.md`, loyiha README | [guide/03-planning.md](03-planning.md) |
| 4. Qurish | Coding agent bilan bosqichma-bosqich quriladi; har qarorni so'raysiz: "nega?" | Kod, testlar, CHANGELOG, versiya teglari | [guide/04-build.md](04-build.md) |
| 5. Deploy | Loyihani internetga chiqarasiz | Jonli havola, `docs/DEPLOY.md` | [guide/05-ship.md](05-ship.md) |
| 6. Xulosa | Nimani o'rganganingizni o'z so'zlaringiz bilan yozasiz | `PORTFOLIO.md` | [guide/06-portfolio.md](06-portfolio.md) |

Yaxshi prompt yozish bo'yicha: [guide/PROMPTING.md](PROMPTING.md).

GitHub ni bilmasangiz, shundan boshlang: [guide/GITHUB.md](GITHUB.md) (akkaunt, asosiy so'zlar, kichik commitlar).

Loyihangizni bitta sahifada kuzatish: [guide/TRACKER.md](TRACKER.md) (versiyalar, vazifalar, kutilayotgan qarorlar, xarajatlar).

Koddan tashqari: AI davrida ishga kirish uchun yana nimalar kerak — [guide/BEYOND-CODE.md](BEYOND-CODE.md).

## Mentor buyruqlari

Istalgan vositada shu so'zni alohida xabar qilib yozing (Claude Code va Gemini CLI da `/baho` kabi slash buyruq ham bor):

| Buyruq | Nima qiladi |
|---|---|
| `holat` | Loyiha qayerda turibdi: faza, bosqich, ochiq vazifalar |
| `baho` | Bugungi promptlaringizni baholaydi: o'rtacha ball, 3 ta zaif tomon, qayta yozilgan misollar |
| `tushuntir` | Oxirgi o'zgarishni qadamma-qadam tushuntiradi va bitta savol beradi |
| `savol` | O'rganganlaringiz bo'yicha kichik test |
| `keyingi` | Keyingi aniq qadamni taklif qiladi |
| `saqla` | `TODOS.md` va `CHANGELOG.md` ni yangilaydi, hujjatlarni tekshiradi, commit xabarini taklif qiladi |
| `osish` | `ai-log/PROGRESS.md`: promptlaringiz qanchalik yaxshilangani |
| `portfolio` | `PORTFOLIO.md` ni to'ldirish uchun intervyu |

## Fayllar xaritasi

```text
AGENTS.md              ← AI uchun barcha qoidalar (bitta manba)
CLAUDE.md, GEMINI.md   ← AGENTS.md ga yo'naltiradi
TODOS.md               ← hozir qayerdamiz (## Now), vazifalar, fazalar
VERSION, CHANGELOG.md  ← versiyalar va o'zgarishlar
PORTFOLIO.md           ← oxirida siz yozasiz
docs/
  PRD.md, OPEN_QUESTIONS.md (siz yoki buyurtmachi hal qiladigan savollar), RESEARCH.md, ARCHITECTURE.md, STAGES.md, DEPLOY.md
  brainstorm/          ← brainstorm suhbatlari xulosalari
  decisions.md         ← har bir muhim qaror: nega, nima rad etildi, qachon qayta ko'rish
  lessons.md           ← xatolar va ulardan chiqarilgan qoidalar
  README_TEMPLATE.md   ← loyiha README si shu tuzilmada yoziladi
ai-log/
  raw/                 ← promptlaringiz (avtomatik, tahrirlamang)
  sessions/            ← AI baholari va fikr-mulohazalari
  LEARNING.md          ← nimani o'rgandingiz
  COSTS.md             ← vaqt, tokenlar, pul: loyiha qanchaga tushdi
  PROGRESS.md          ← o'sish statistikasi
projects/              ← loyiha g'oyalari va asosiy topshiriq
guide/                 ← har faza uchun qo'llanma
scripts/               ← hooklar: prompt logger, xavfsizlik, hujjat tekshiruvi, statistika
```

## Topshiriq va topshirish

Asosiy topshiriq: **[projects/mall-portal](../projects/mall-portal/README.md)** — real buyurtmachi bilan bo'lgan suhbat asosida savdo markazi uchun onlayn portal.
Hamma bir xil loyihani qiladi, lekin har kimning yechimi, dizayni va qarashi o'zgacha bo'ladi.

**1–2 hafta ichida** natijani yuboring: [SUBMISSION.md](../SUBMISSION.md).
Eng yaxshi ishlar mualliflari Mohirdev jamoasiga taklif qilinishi mumkin.

Keyin to'xtamang: [projects/SUGGESTED_PROJECTS.md](../projects/SUGGESTED_PROJECTS.md) dan yana 3–4 ta loyiha tanlang. Har biri bilimingizdagi **boshqa** bo'shliqni to'ldirsin.

---

<sub>Shablonni o'zgartirmoqchi bo'lsangiz, qoidalarni faqat `AGENTS.md` da tahrirlang.</sub>
