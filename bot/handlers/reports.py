from html import escape

from core.utils.tz import now_tashkent

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from core.ai.analytics import generate_monthly_report
from db.base import async_session_maker
from db.repositories.transaction_repo import TransactionRepository

router = Router()


@router.message(Command("report"))
@router.message(F.text == "📊 Отчёт")
async def cmd_report(message: Message):
    user_id = message.from_user.id
    now = now_tashkent()

    await message.answer("⏳ Формирую отчёт...")

    async with async_session_maker() as session:
        repo = TransactionRepository(session)
        summary = await repo.get_monthly_summary(user_id, now.year, now.month)
        category_stats = await repo.get_category_stats(user_id, now.year, now.month)

        # Прошлый месяц для сравнения
        prev_month = now.month - 1 or 12
        prev_year = now.year if now.month > 1 else now.year - 1
        prev_summary = await repo.get_monthly_summary(user_id, prev_year, prev_month)

    if not summary["income"] and not summary["expense"]:
        await message.answer("📭 За этот месяц нет данных.")
        return

    report_text = await generate_monthly_report(summary, category_stats, prev_summary)
    await message.answer(escape(report_text), parse_mode="HTML")
