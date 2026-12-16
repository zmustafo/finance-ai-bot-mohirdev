"""
Ежедневный визуальный отчёт — отправляется в 22:00 UTC+5.
Только пользователям с daily_report_enabled=True.
"""
import io
import logging

from aiogram import Bot
from sqlalchemy import select

from core.reports.daily_image import build_daily_report
from db.base import async_session_maker
from db.models.user import User

logger = logging.getLogger(__name__)

REPORT_HOUR   = 22
REPORT_MINUTE = 0
REPORT_TZ     = "Asia/Tashkent"


async def send_daily_reports(bot: Bot) -> None:
    """Отправляет визуальный отчёт всем пользователям с daily_report_enabled=True."""
    async with async_session_maker() as session:
        result = await session.execute(
            select(User.telegram_id).where(User.daily_report_enabled == True)
        )
        user_ids = [row[0] for row in result.all()]

    logger.info("Sending daily report to %d users", len(user_ids))

    for telegram_id in user_ids:
        try:
            async with async_session_maker() as session:
                image_bytes = await build_daily_report(telegram_id, session)

            if image_bytes is None:
                continue

            from aiogram.types import BufferedInputFile
            photo = BufferedInputFile(image_bytes, filename="daily_report.png")
            await bot.send_photo(
                chat_id=telegram_id,
                photo=photo,
                caption="📊 <b>Ежедневный отчёт</b>\n\nВаша финансовая сводка за сегодня.",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.warning("Daily report failed for user %d: %s", telegram_id, e)
