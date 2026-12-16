"""
Сборщик финансового контекста пользователя для AI.
Формирует текстовый снимок всего финансового состояния — передаётся в системный промпт.
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.utils.tz import now_tashkent
from db.models.transaction import Transaction, TransactionType
from db.repositories.budget_repo import BudgetRepository
from db.repositories.credit_repo import CreditRepository
from db.repositories.debt_repo import DebtRepository
from db.repositories.deposit_repo import DepositRepository
from db.repositories.goal_repo import GoalRepository
from db.repositories.transaction_repo import TransactionRepository


async def build_financial_context(user_id: int, session: AsyncSession) -> str:
    """Собирает полный финансовый профиль пользователя в текстовый блок."""
    now = now_tashkent()
    lines: list[str] = []

    # ── Транзакции: текущий месяц ────────────────────────────────────────
    tx_repo = TransactionRepository(session)
    cat_stats = await tx_repo.get_category_stats(user_id, now.year, now.month)

    # Получаем краткую сводку доходов/расходов
    month_start = datetime(now.year, now.month, 1)
    month_end = datetime(now.year + 1, 1, 1) if now.month == 12 else datetime(now.year, now.month + 1, 1)

    inc_result = await session.execute(
        select(func.sum(Transaction.amount)).where(
            Transaction.user_id == user_id,
            Transaction.type == TransactionType.INCOME,
            Transaction.date >= month_start,
            Transaction.date < month_end,
        )
    )
    exp_result = await session.execute(
        select(func.sum(Transaction.amount)).where(
            Transaction.user_id == user_id,
            Transaction.type == TransactionType.EXPENSE,
            Transaction.date >= month_start,
            Transaction.date < month_end,
        )
    )
    total_income = float(inc_result.scalar() or 0)
    total_expense = float(exp_result.scalar() or 0)

    lines.append(f"📅 Текущий месяц ({now.strftime('%B %Y')}):")
    lines.append(f"  Доходы: {total_income:,.0f} UZS")
    lines.append(f"  Расходы: {total_expense:,.0f} UZS")
    lines.append(f"  Баланс: {total_income - total_expense:+,.0f} UZS")

    if cat_stats:
        lines.append("  Расходы по категориям:")
        for s in cat_stats[:8]:
            lines.append(f"    • {s['category']}: {s['total']:,.0f} UZS")

    # ── Бюджеты ──────────────────────────────────────────────────────────
    budget_repo = BudgetRepository(session)
    budgets = await budget_repo.get_all(user_id)
    if budgets:
        lines.append("\n🎯 Бюджеты по категориям:")
        spent_map = {s["category"]: s["total"] for s in cat_stats}
        for b in budgets:
            limit = float(b.limit_amount)
            spent = spent_map.get(b.category, 0.0)
            pct = (spent / limit * 100) if limit > 0 else 0
            status = "⚠️ ПРЕВЫШЕН" if pct >= 100 else (f"⚠️ {pct:.0f}%" if pct >= 80 else f"{pct:.0f}%")
            lines.append(f"  • {b.category}: {spent:,.0f}/{limit:,.0f} UZS ({status})")

    # ── Долги ─────────────────────────────────────────────────────────────
    debt_repo = DebtRepository(session)
    active_debts = await debt_repo.get_all(user_id, status="active")
    if active_debts:
        they_owe = [(d.person_name, float(d.amount) - float(d.paid_amount), d.currency)
                    for d in active_debts if d.direction == "they_owe"]
        i_owe = [(d.person_name, float(d.amount) - float(d.paid_amount), d.currency)
                 for d in active_debts if d.direction == "i_owe"]
        if they_owe:
            total = sum(v for _, v, _ in they_owe)
            lines.append(f"\n💰 Мне должны (всего {total:,.0f} UZS):")
            for name, val, cur in they_owe[:5]:
                lines.append(f"  • {name}: {val:,.0f} {cur}")
        if i_owe:
            total = sum(v for _, v, _ in i_owe)
            lines.append(f"\n📤 Я должен (всего {total:,.0f} UZS):")
            for name, val, cur in i_owe[:5]:
                lines.append(f"  • {name}: {val:,.0f} {cur}")

    # ── Кредиты ───────────────────────────────────────────────────────────
    credit_repo = CreditRepository(session)
    credits = await credit_repo.get_all(user_id, active_only=True)
    if credits:
        lines.append(f"\n🏦 Активные кредиты ({len(credits)} шт.):")
        for c in credits:
            remaining = float(c.total_amount) - float(c.paid_amount)
            next_pay = c.next_payment_date.strftime("%d.%m.%Y") if c.next_payment_date else "—"
            lines.append(
                f"  • {c.bank_name}: остаток {remaining:,.0f} {c.currency}, "
                f"платёж {float(c.monthly_payment):,.0f} {c.currency}/мес, след. {next_pay}"
            )

    # ── Вклады ────────────────────────────────────────────────────────────
    deposit_repo = DepositRepository(session)
    deposits = await deposit_repo.get_all(user_id)
    if deposits:
        total_dep = sum(float(d.amount) for d in deposits)
        lines.append(f"\n💵 Вклады (всего {total_dep:,.0f} UZS):")
        for d in deposits:
            closes = d.closes_at.strftime("%d.%m.%Y") if hasattr(d, "closes_at") else "—"
            interest = float(d.interest_earned) if hasattr(d, "interest_earned") else 0
            lines.append(
                f"  • {d.bank_name}: {float(d.amount):,.0f} {d.currency} "
                f"@ {d.rate}% — доход ~{interest:,.0f} {d.currency}, до {closes}"
            )

    # ── Цели ──────────────────────────────────────────────────────────────
    goal_repo = GoalRepository(session)
    goals = await goal_repo.get_all(user_id)
    if goals:
        lines.append(f"\n🎯 Финансовые цели ({len(goals)} шт.):")
        for g in goals:
            pct = g.pct
            lines.append(
                f"  • {g.emoji} {g.title}: {float(g.saved):,.0f}/{float(g.target):,.0f} {g.currency} ({pct:.0f}%)"
            )

    return "\n".join(lines) if lines else "Финансовых данных пока нет."
