"""
Ежедневный финансовый пульс — планировщик APScheduler.
Каждое утро в 09:00 UTC+5 отправляет краткую AI-сводку пользователям с pulse_enabled=True.
Каждый вечер в 22:00 UTC+5 отправляет визуальный отчёт пользователям с daily_report_enabled=True.
"""
import logging
from html import escape

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from core.ai.pulse import generate_pulse
from db.base import async_session_maker
from db.models.user import User
from bot.schedulers.payment_reminders import send_payment_reminders
from bot.schedulers.budget_alerts import check_budget_alerts
from bot.schedulers.daily_report import send_daily_reports

logger = logging.getLogger(__name__)

PULSE_HOUR   = 9
PULSE_MINUTE = 0
PULSE_TZ     = "Asia/Tashkent"


async def send_daily_pulse(bot: Bot) -> None:
    """Отправляет финансовый пульс пользователям с pulse_enabled=True."""
    async with async_session_maker() as session:
        result = await session.execute(
            select(User.telegram_id).where(User.pulse_enabled == True)
        )
        user_ids = [row[0] for row in result.all()]

    logger.info("Sending daily pulse to %d users", len(user_ids))

    for telegram_id in user_ids:
        try:
            async with async_session_maker() as session:
                text = await generate_pulse(telegram_id, session)
            if text is None:
                logger.info("Pulse skipped for user %d (new or no transactions)", telegram_id)
                continue
            await bot.send_message(
                chat_id=telegram_id,
                text=f"☀️ <b>Финансовый пульс</b>\n\n{escape(text)}",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.warning("Pulse failed for user %d: %s", telegram_id, e)


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    """Создаёт и возвращает настроенный планировщик."""
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        send_daily_pulse,
        trigger=CronTrigger(hour=PULSE_HOUR, minute=PULSE_MINUTE, timezone=PULSE_TZ),
        args=[bot],
        id="daily_pulse",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Напоминания об оплате — 08:30 по Ташкенту
    scheduler.add_job(
        send_payment_reminders,
        trigger=CronTrigger(hour=8, minute=30, timezone=PULSE_TZ),
        args=[bot],
        id="payment_reminders",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Проверка бюджетов — каждые 2 часа
    scheduler.add_job(
        check_budget_alerts,
        trigger=CronTrigger(hour="*/2", minute=0, timezone=PULSE_TZ),
        args=[bot],
        id="budget_alerts",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Ежедневный визуальный отчёт — 22:00 по Ташкенту
    scheduler.add_job(
        send_daily_reports,
        trigger=CronTrigger(hour=22, minute=0, timezone=PULSE_TZ),
        args=[bot],
        id="daily_report",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Обновление курсов валют — каждый час
    scheduler.add_job(
        _refresh_currency,
        trigger=CronTrigger(minute=5, timezone=PULSE_TZ),  # каждый час в :05
        id="currency_refresh",
        replace_existing=True,
        misfire_grace_time=600,
    )
    return scheduler


async def _refresh_currency():
    """Фоновое обновление курсов валют из ЦБ РУз."""
    try:
        from api.routers.currency import auto_refresh_currency
        await auto_refresh_currency()
    except Exception as e:
        logger.warning(f"Currency auto-refresh failed: {e}")
