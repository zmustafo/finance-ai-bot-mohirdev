"""
Напоминания о сохранённых платежах.
Каждый день в 08:30 UTC+5 (03:30 UTC) проверяем,
у кого через 1, 2 или 3 дня наступает день оплаты, и шлём уведомление.
"""
import logging
from html import escape

from core.utils.tz import now_tashkent
from core.utils.safe_send import safe_send
from aiogram import Bot
from sqlalchemy import select

from db.base import async_session_maker
from db.models.saved_payment import SavedPayment

logger = logging.getLogger(__name__)

def _fmt_amount(amount: float) -> str:
    return f"{int(amount):,}".replace(",", " ")


async def send_payment_reminders(bot: Bot) -> None:
    """Отправляет напоминания пользователям у которых скоро день оплаты."""
    now_utc5 = now_tashkent()
    today = now_utc5.day

    # Проверяем today, today+1, today+2, today+3
    # (учитываем переход месяца)
    def day_offset(offset: int) -> int:
        import calendar
        days_in_month = calendar.monthrange(now_utc5.year, now_utc5.month)[1]
        return ((today - 1 + offset) % days_in_month) + 1

    remind_days = {
        day_offset(0): "🔴 Сегодня день оплаты!",
        day_offset(1): "🟡 Завтра срок оплаты",
        day_offset(3): "🔵 Через 3 дня оплата",
    }

    async with async_session_maker() as session:
        # Загружаем все платежи у которых due_day попадает в напоминания
        result = await session.execute(
            select(SavedPayment).where(
                SavedPayment.due_day.in_(list(remind_days.keys()))
            )
        )
        payments = result.scalars().all()

    if not payments:
        return

    # Группируем по пользователю
    by_user: dict[int, list[tuple[SavedPayment, str]]] = {}
    for p in payments:
        label = remind_days[p.due_day]
        by_user.setdefault(p.user_id, []).append((p, label))

    logger.info("Sending payment reminders to %d users", len(by_user))

    for user_id, items in by_user.items():
        try:
            lines = ["💳 <b>Напоминание об оплате</b>\n"]
            for p, label in items:
                lines.append(
                    f"{label}\n"
                    f"<b>{escape(p.name)}</b> — {_fmt_amount(float(p.amount))} UZS\n"
                    f"📅 {p.due_day}-го числа каждого месяца"
                )
                if p.note:
                    lines.append(f"📝 {escape(p.note)}")
                lines.append("")

            await safe_send(bot, user_id, text="\n".join(lines))
        except Exception as e:
            logger.warning("Payment reminder failed for user %d: %s", user_id, e)
