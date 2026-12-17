"""
Ежедневная проверка бюджетов по категориям.
Отправляет уведомления пользователям когда расходы достигают 80% или 100% лимита.
"""
import logging
from collections import defaultdict
from html import escape

from aiogram import Bot
from sqlalchemy import select

from core.utils.tz import now_tashkent
from core.utils.safe_send import safe_send
from db.base import async_session_maker
from db.models.budget import Budget
from db.repositories.budget_repo import BudgetRepository
from db.repositories.transaction_repo import TransactionRepository

logger = logging.getLogger(__name__)


async def check_budget_alerts(bot: Bot) -> None:
    """Проверяет расходы по всем категориям и отправляет уведомления при достижении лимита."""
    now = now_tashkent()
    month_str = now.strftime("%Y-%m")  # e.g. "2026-03"

    async with async_session_maker() as session:
        budget_repo = BudgetRepository(session)
        all_budgets = await budget_repo.get_all_users_budgets()

        if not all_budgets:
            return

        # Группируем по user_id для батчевой обработки
        by_user: dict[int, list[Budget]] = defaultdict(list)
        for b in all_budgets:
            by_user[b.user_id].append(b)

        tx_repo = TransactionRepository(session)

        for user_id, budgets in by_user.items():
            # Получаем статистику расходов по категориям за текущий месяц
            stats = await tx_repo.get_category_stats(user_id, now.year, now.month)
            spent_map: dict[str, float] = {s["category"]: s["total"] for s in stats}

            for budget in budgets:
                limit = float(budget.limit_amount)
                spent = spent_map.get(budget.category, 0.0)

                if limit <= 0:
                    continue

                pct = (spent / limit) * 100

                # 100% уведомление
                if pct >= 100 and budget.alerted_100_month != month_str:
                    try:
                        await safe_send(bot, user_id, text=(
                            f"🚨 <b>Лимит бюджета превышен!</b>\n\n"
                            f"📂 Категория: <b>{escape(budget.category)}</b>\n"
                            f"💸 Потрачено: <b>{spent:,.0f} UZS</b>\n"
                            f"🎯 Лимит: <b>{limit:,.0f} UZS</b>\n"
                            f"📊 Использовано: <b>{pct:.0f}%</b>"
                        ))
                        await budget_repo.update_alert_flag(budget.id, 100, month_str)
                        logger.info("Sent 100%% budget alert to user %d for budget %d", user_id, budget.id)
                    except Exception as e:
                        logger.warning("Failed to send 100%% alert to user %d: %s", user_id, e)

                # 80% уведомление (только если 100% ещё не отправлено в этом месяце)
                elif pct >= 80 and budget.alerted_80_month != month_str and budget.alerted_100_month != month_str:
                    try:
                        await safe_send(bot, user_id, text=(
                            f"⚠️ <b>Бюджет на исходе</b>\n\n"
                            f"📂 Категория: <b>{escape(budget.category)}</b>\n"
                            f"💸 Потрачено: <b>{spent:,.0f} UZS</b> из <b>{limit:,.0f} UZS</b>\n"
                            f"📊 Использовано: <b>{pct:.0f}%</b>\n\n"
                            f"💡 Остаток: <b>{limit - spent:,.0f} UZS</b>"
                        ))
                        await budget_repo.update_alert_flag(budget.id, 80, month_str)
                        logger.info("Sent 80%% budget alert to user %d for budget %d", user_id, budget.id)
                    except Exception as e:
                        logger.warning("Failed to send 80%% alert to user %d: %s", user_id, e)
