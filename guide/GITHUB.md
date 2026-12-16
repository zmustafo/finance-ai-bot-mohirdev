# GitHub: nima va nega

## Git va GitHub
- **Git** — loyihangiz uchun "vaqt mashinasi". Har bir saqlangan qadam (**commit**) tarixda qoladi:
  istalgan payt ko'rish yoki orqaga qaytish mumkin.
- **GitHub** — shu tarix internetda saqlanadigan joy: zaxira nusxa, boshqalar bilan ishlash joyi va
  sizning **ochiq portfoliongiz**. Ish beruvchi ko'pincha CV dan oldin GitHub profilingizni ochadi.

## Nega birinchi kundan?
Faqat kod emas: birinchi brainstormdan boshlab har bir hujjat va qaror. Commit tarixi sizning
qadamma-qadam ishlaganingizni isbotlaydi: AI bergan bitta katta "dump" emas.

## Akkaunt va birinchi repo (5 daqiqa)
1. [github.com](https://github.com) → **Sign up**. Username ni jiddiy tanlang: u portfoliongiz manzili bo'ladi.
2. Profilingizga rasm va qisqa bio qo'shing.
3. Kompyuterga Git o'rnating: [git-scm.com](https://git-scm.com/downloads). Tekshirish: `git --version`.
4. Bir marta sozlang:
   ```bash
   git config --global user.name "Ism Familiya"
   git config --global user.email "github-dagi-email@example.com"
   ```
5. Shu shablondan repo oching (**Use this template**) va `git clone` qiling.

## Asosiy so'zlar
| So'z | Ma'nosi |
|---|---|
| repository (repo) | Loyiha papkasi va uning butun tarixi |
| commit | Saqlangan bitta qadam, izoh bilan |
| push | Commitlarni GitHub ga yuborish |
| pull | GitHub dagi o'zgarishlarni olish |
| branch | Asosiy versiyaga tegmasdan alohida ishlash yo'li |
| tag | Versiya belgisi (`v0.1.0`) |
| README | Loyihaning "yuzi": birinchi ko'rinadigan fayl |

## Qoida: kichik commitlar
- **Bitta kichik, ishlaydigan qadam = bitta commit.** Yarim loyihani bitta commitga solmang.
- Nega: biror narsa buzilsa, **bir qadam orqaga** qaytasiz, noldan boshlamaysiz.
- Aniq xabar yozing ([Conventional Commits](https://www.conventionalcommits.org/)):
  `feat: do'kon qidiruvi`, `fix: xarita noto'g'ri qavatni ko'rsatyapti`, `docs: PRD yangilandi`.
- AI har qadamdan keyin commit taklif qiladi. Rozi bo'lishdan oldin nima o'zgarganini ko'ring: `git diff`.
- Orqaga qaytish: `git log --oneline` (tarix), `git revert <commit>` (o'zgarishni bekor qilish).

## Repodagi loyiha fayllari
README · VERSION · CHANGELOG · TODOS · docs/decisions.md · docs/OPEN_QUESTIONS.md · ai-log/COSTS.md.
Ular nima ekanini `AGENTS.md` 6-bo'limida ko'ring. Hammasini bir sahifada ko'rish: [TRACKER.md](TRACKER.md).
