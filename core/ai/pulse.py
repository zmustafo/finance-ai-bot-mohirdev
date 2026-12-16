"""
Финансовый пульс — ежедневная AI-сводка для пользователя.
Вызывается планировщиком каждое утро.
"""
from datetime import datetime, timedelta
from typing import Optional

from core.utils.tz import now_tashkent

import anthropic
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import settings
from db.models.transaction import Transaction, TransactionType
from db.models.user import User

client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

PULSE_PROMPT = """Ты — дружелюбный финансовый ассистент. Дай краткую утреннюю сводку пользователю.

Данные за вчера и текущий месяц:
{context}

Напиши 3-4 коротких предложения:
1. Сколько потрачено вчера (если есть транзакции) или отметь что вчера расходов не было
2. Топ-категория расходов за месяц (если есть)
3. Короткий мотивирующий совет или наблюдение

Язык: {lang}
Стиль: дружелюбный, без лишних слов, без заголовков и маркдауна.
"""


async def should_send_pulse(telegram_id: int, session: AsyncSession) -> bool:
    """Возвращает True если пользователю нужно отправить пульс."""
    # Пропустить если зарегистрирован менее 24 часов назад
    result = await session.execute(
        select(User.created_at).where(User.telegram_id == telegram_id)
    )
    created_at = result.scalar_one_or_none()
    if created_at and (now_tashkent() - created_at).total_seconds() < 86400:
        return False

    # Пропустить если нет ни одной транзакции за всё время
    result = await session.execute(
        select(func.count(Transaction.id)).where(
            Transaction.user_id == telegram_id,
            Transaction.is_active == True,
        )
    )
    total_txs = result.scalar() or 0
    return total_txs > 0


async def generate_pulse(telegram_id: int, session: AsyncSession, lang: str | None = None) -> Optional[str]:
    """
    Генерирует утренний финансовый пульс для пользователя.
    Возвращает None если пульс не нужно отправлять.
    lang берётся из БД если не передан явно.
    """
    if not await should_send_pulse(telegram_id, session):
        return None

    if lang is None:
        result = await session.execute(select(User.lang).where(User.telegram_id == telegram_id))
        lang = result.scalar_one_or_none() or "ru"

    now = now_tashkent()
    yesterday = now.date() - timedelta(days=1)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = datetime.combine(yesterday, datetime.min.time())
    yesterday_end = datetime.combine(yesterday, datetime.max.time())

    # Расходы за вчера
    result = await session.execute(
        select(func.sum(Transaction.amount))
        .where(
            Transaction.user_id == telegram_id,
            Transaction.type == TransactionType.EXPENSE,
            Transaction.is_active == True,
            Transaction.date >= yesterday_start,
            Transaction.date <= yesterday_end,
        )
    )
    yesterday_spent = float(result.scalar() or 0)

    # Расходы по категориям за текущий месяц
    result = await session.execute(
        select(Transaction.category, func.sum(Transaction.amount).label("total"))
        .where(
            Transaction.user_id == telegram_id,
            Transaction.type == TransactionType.EXPENSE,
            Transaction.is_active == True,
            Transaction.date >= month_start,
        )
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
        .limit(3)
    )
    cat_rows = result.all()

    # Общие расходы за месяц
    result = await session.execute(
        select(func.sum(Transaction.amount))
        .where(
            Transaction.user_id == telegram_id,
            Transaction.type == TransactionType.EXPENSE,
            Transaction.is_active == True,
            Transaction.date >= month_start,
        )
    )
    month_spent = float(result.scalar() or 0)

    # Формируем контекст
    context_lines = [
        f"Расходы за вчера ({yesterday.strftime('%d.%m')}): {yesterday_spent:,.0f} UZS"
        if yesterday_spent > 0
        else f"Вчера ({yesterday.strftime('%d.%m')}) расходов не было.",
        f"Расходы за текущий месяц: {month_spent:,.0f} UZS",
    ]
    if cat_rows:
        top_cats = ", ".join(
            f"{r.category or 'Прочее'} ({float(r.total):,.0f})" for r in cat_rows
        )
        context_lines.append(f"Топ категории месяца: {top_cats}")

    context = "\n".join(context_lines)
    lang_name = "русский" if lang == "ru" else "узбекский (o'zbek)"

    response = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=256,
        messages=[
            {
                "role": "user",
                "content": PULSE_PROMPT.format(context=context, lang=lang_name),
            }
        ],
    )
    return response.content[0].text.strip()
