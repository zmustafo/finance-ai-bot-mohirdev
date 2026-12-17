"""
Точка входа.
Dev-режим:  бот (polling) + FastAPI одновременно.
Prod-режим: бот (webhook) + FastAPI.
"""
import asyncio
import logging
import os

import uvicorn

from config.settings import settings

# Railway задаёт PORT автоматически; fallback — settings.app_port
_PORT = int(os.environ.get("PORT", settings.app_port))


def proxy_args() -> dict:
    """Адрес клиента из X-Forwarded-For uvicorn берёт только от прокси из FORWARDED_ALLOW_IPS;
    без настройки — адрес соединения (по умолчанию uvicorn доверял бы 127.0.0.1)."""
    trusted = settings.forwarded_allow_ips
    return {"proxy_headers": bool(trusted), "forwarded_allow_ips": trusted or None}


async def _init_db():
    """Создаём таблицы до старта бота/API — чтобы не было гонки."""
    from db.base import engine, Base
    from db.models import Transaction, Debt, Credit, User, Report  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logging.info("DB tables ensured.")


async def run_dev():
    """Polling + FastAPI параллельно."""
    from bot.main import create_bot
    from bot.schedulers.daily_pulse import create_scheduler
    from api.main import app

    await _init_db()
    bot, dp = await create_bot()
    from core.bot_instance import set_bot
    set_bot(bot)
    await bot.delete_webhook(drop_pending_updates=True)

    scheduler = create_scheduler(bot)
    scheduler.start()
    logging.info("Scheduler started (dev mode).")

    # FastAPI сервер
    api_config = uvicorn.Config(
        app,
        host=settings.app_host,
        port=_PORT,
        log_level="warning",
        **proxy_args(),
    )
    api_server = uvicorn.Server(api_config)

    # Запускаем бота и API параллельно
    try:
        await asyncio.gather(
            dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types()),
            api_server.serve(),
        )
    finally:
        scheduler.shutdown(wait=False)


async def run_webhook():
    """Webhook + FastAPI (prod)."""
    if not settings.webhook_secret:
        raise SystemExit(
            "WEBHOOK_SECRET не задан: без него вебхук не примет обновления Telegram. "
            "Задай случайную строку 32+ символа из A-Z, a-z, 0-9, _ и - (пример — в .env.example)."
        )
    from bot.main import create_bot
    from bot.schedulers.daily_pulse import create_scheduler
    from api.main import app
    from api.routers.webhook import set_bot_and_dp

    await _init_db()
    bot, dp = await create_bot()
    set_bot_and_dp(bot, dp)
    from core.bot_instance import set_bot
    set_bot(bot)

    # Секрет — не в адресе: Telegram присылает его в заголовке X-Telegram-Bot-Api-Secret-Token
    webhook_url = f"{settings.webhook_url}/webhook"
    await bot.set_webhook(webhook_url, secret_token=settings.webhook_secret)
    logging.info("Webhook set: %s", webhook_url)

    scheduler = create_scheduler(bot)
    scheduler.start()
    logging.info("Scheduler started (webhook mode).")

    if not settings.forwarded_allow_ips:
        logging.warning(
            "FORWARDED_ALLOW_IPS не задан: за прокси все пользователи получат адрес прокси — общий лимит "
            "запросов и общую блокировку, вместе с вебхуком. Задай адрес прокси (docs/DEPLOY.md)."
        )
    api_config = uvicorn.Config(
        app,
        host=settings.app_host,
        port=_PORT,
        log_level="info",
        access_log=False,  # журнал запросов не ведём: в адресах бывают имена
        **proxy_args(),
    )
    server = uvicorn.Server(api_config)
    try:
        await server.serve()
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    if settings.webhook_url:
        asyncio.run(run_webhook())
    else:
        asyncio.run(run_dev())
