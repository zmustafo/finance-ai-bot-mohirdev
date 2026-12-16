# Faza 5 — Deploy

**Maqsad:** loyiha internetda ishlasin, ish beruvchi havolani ochib ko'ra olsin.
**Natija:** jonli havola `README.md` da, `docs/DEPLOY.md`.

1. AI dan stackingizga mos bepul yoki arzon hosting variantlarini so'rang va solishtiring.
   Tanlovni `docs/decisions.md` ga yozing.
2. Environment o'zgaruvchilarni `.env.example` da hujjatlashtiring (qiymatsiz).
3. Deploy qiling. Xatolarni AI bilan birga tuzating va **nima bo'lganini tushuning**:
   build, environment, domen, HTTPS — bular ko'pchilik junior bilmaydigan mavzular.
4. `README.md` ga jonli havola va 2–3 ta skrinshot qo'shing.
5. `docs/DEPLOY.md`: boshqa odam shu bo'yicha qayta deploy qila olsin, va **qanday orqaga qaytarish (rollback)** yozilgan bo'lsin. Server bo'lsa, `GET /health` qo'shing.
6. `VERSION` va `CHANGELOG.md` ni yangilang (masalan `1.0.0`), teg qo'ying.
