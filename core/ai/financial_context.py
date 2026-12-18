"""
Сборщик финансового контекста пользователя для AI.
Формирует текстовый снимок всего финансового состояния — передаётся в системный промпт.
"""
from sqlalchemy.ext.asyncio import AsyncSession

from core.services.debts import debt_totals
from core.utils.tz import now_tashkent
from db.repositories.budget_repo import BudgetRepository
from db.repositories.credit_repo import CreditRepository
from db.repositories.debt_repo import DebtRepository
from db.repositories.deposit_repo import DepositRepository
from db.repositories.goal_repo import GoalRepository
from db.repositories.transaction_repo import TransactionRepository


def _money(value, sign: bool = False) -> str:
    """Сумма с разделителем тысяч; копейки — только если есть (12.5, а не 12 или 12.50)."""
    text = f"{float(value):{'+' if sign else ''},.2f}"
    return text[:-3] if text.endswith(".00") else text.rstrip("0")


async def build_financial_context(user_id: int, session: AsyncSession) -> str:
    """Собирает полный финансовый профиль пользователя в текстовый блок."""
    now = now_tashkent()
    lines: list[str] = []

    # ── Транзакции: текущий месяц ────────────────────────────────────────
    tx_repo = TransactionRepository(session)
    cat_stats = await tx_repo.get_category_stats(user_id, now.year, now.month)

    # Доход и расход месяца — без операций по долгам и снятых операций, по валютам отдельно
    summary = await tx_repo.get_monthly_summary(user_id, now.year, now.month)
    income, expense = summary["income"], summary["expense"]
    currencies = sorted(income.keys() | expense.keys())

    lines.append(f"📅 Текущий месяц ({now.strftime('%B %Y')}):")
    for kind, by_cur in (("Доходы", income), ("Расходы", expense)):
        for cur in currencies:
            lines.append(f"  {kind}: {_money(by_cur.get(cur, 0))} {cur}")
    for cur in currencies:
        lines.append(f"  Баланс: {_money(income.get(cur, 0) - expense.get(cur, 0), sign=True)} {cur}")

    if cat_stats:
        lines.append("  Расходы по категориям:")
        for s in cat_stats[:8]:
            lines.append(f"    • {s['category']}: {_money(s['total'])} {s['currency']}")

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
    # Итоги — из сервиса долгов: строка на направление и валюту, валюты не складываются
    titles = {"they_owe": "Мне должны", "i_owe": "Я должен"}
    totals = await debt_totals(session, user_id=user_id)
    if any(total > 0 for total in totals.values()):
        lines.append("\n💰 Долги (остатки открытых долгов):")
        for direction, title in titles.items():
            for (d, cur), total in sorted(totals.items()):
                if d == direction and total > 0:
                    lines.append(f"  {title}: {_money(total)} {cur}")
    active_debts = await DebtRepository(session).get_all(user_id, status="active")
    for direction, title in titles.items():
        people = [d for d in active_debts if d.direction == direction]
        if people:
            lines.append(f"  {title} — люди:")
            for d in people[:5]:
                lines.append(f"    • {d.person_name}: {_money(d.amount - d.paid_amount)} {d.currency}")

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
