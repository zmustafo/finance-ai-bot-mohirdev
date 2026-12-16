# Changelog

Notable changes to this project. Newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions: [SemVer](https://semver.org/).

<!--
Every release (end of a stage) gets one entry. The version in parentheses equals the VERSION file.

## YYYY-MM-DD — Short description (X.Y.Z)
Source: <who asked>, <date> (<their words or the reason>)

### Added
- One item per bullet; the first line stands alone.
### Changed
### Fixed
### Removed

Then: git tag -a vX.Y.Z -m "Short description" && git push --tags
-->

## 2026-12-17 — База до интенсива (0.9.0)
Source: владелец, 2026-12-17 («перенеси код v0.9.0 в корень репо как исходное состояние»; тег: https://github.com/zmustafo/finance-ai-bot/tree/v0.9.0)

### Added
- Код Finance AI Bot v0.9.0 без изменений: Telegram-бот (`bot/`), API на FastAPI (`api/`), админ-панель (`admin/`), Mini App на React (`mini_app/`), ядро (`core/`), модели, репозитории и миграции (`db/`), точка входа `main.py`.
- Конфигурация и деплой базы: `config/`, `Dockerfile`, `docker-compose.yml`, `alembic.ini`, `Procfile`, `railway.toml`, `requirements.txt`, `.dockerignore`.
- Лицензия `LICENSE` — GNU AGPL-3.0.
### Changed
- `docs/DEPLOY.md` — инструкция по деплою базы вместо заготовки шаблона.
- `.gitignore` и `.env.example` объединены из шаблона и базы.
