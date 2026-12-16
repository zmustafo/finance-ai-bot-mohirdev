import calendar
from typing import Optional

from core.utils.tz import now_tashkent

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.models.transaction import Transaction as TxModel
from db.repositories.credit_repo import CreditRepository
from db.repositories.transaction_repo import TransactionRepository

AUTO_SOURCES = ("debt_given", "debt_taken", "debt_returned", "debt_paid")

router = APIRouter()


@router.get("/")
async def dashboard(
    year: Optional[int] = None,
    month: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    now = now_tashkent()
    y = year or now.year
    m = month or now.month

    tx_repo = TransactionRepository(db)
    credit_repo = CreditRepository(db)

    summary = await tx_repo.get_monthly_summary(user_id, y, m)
    categories = await tx_repo.get_category_stats(user_id, y, m)
    credits = await credit_repo.get_all(user_id)

    # Баланс долгов считается из транзакций (транзакционная система)
    debt_rows = await db.execute(
        select(TxModel.source, func.sum(TxModel.amount).label("total"))
        .where(
            TxModel.user_id == user_id,
            TxModel.is_active == True,
            TxModel.source.in_(AUTO_SOURCES),
        )
        .group_by(TxModel.source)
    )
    debt_sums: dict[str, float] = {row.source: float(row.total) for row in debt_rows}
    total_they_owe = max(0.0,
        debt_sums.get("debt_given", 0) - debt_sums.get("debt_returned", 0))
    total_i_owe = max(0.0,
        debt_sums.get("debt_taken", 0) - debt_sums.get("debt_paid", 0))

    total_credit_debt = sum(c.remaining_amount for c in credits)

    return {
        "month": {"year": y, "month": m},
        "summary": summary,
        "top_categories": categories[:6],
        "debts": {"they_owe_me": total_they_owe, "i_owe": total_i_owe},
        "credits": {"total_remaining": total_credit_debt, "count": len(credits)},
    }


@router.get("/forecast")
async def forecast(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Прогноз расходов к концу текущего месяца."""
    now = now_tashkent()
    y, m = now.year, now.month

    # Дней прошло и всего в месяце
    days_elapsed = now.day
    days_total = calendar.monthrange(y, m)[1]

    # Расходы текущего месяца
    tx_repo = TransactionRepository(db)
    cur_summary = await tx_repo.get_monthly_summary(user_id, y, m)
    spent_so_far = sum(cur_summary.get("expense", {}).values())

    # Прогноз: линейная экстраполяция
    projected = round(spent_so_far / days_elapsed * days_total) if days_elapsed > 0 else 0

    # Расходы прошлого месяца
    pm = m - 1 if m > 1 else 12
    py = y if m > 1 else y - 1
    prev_summary = await tx_repo.get_monthly_summary(user_id, py, pm)
    last_month = sum(prev_summary.get("expense", {}).values())

    diff_pct: Optional[float] = None
    if last_month > 0:
        raw = float(projected - last_month) / float(last_month) * 100
        diff_pct = int(raw * 10) / 10

    # Топ-категория по росту расходов (текущий месяц vs прошлый)
    cur_cats = {c["category"]: c["total"] for c in await tx_repo.get_category_stats(user_id, y, m)}
    prev_cats = {c["category"]: c["total"] for c in await tx_repo.get_category_stats(user_id, py, pm)}
    top_growing = None
    max_growth = 0.0
    for cat, val in cur_cats.items():
        prev_val = prev_cats.get(cat, 0)
        growth = val - prev_val
        if growth > max_growth:
            max_growth = growth
            top_growing = cat

    return {
        "days_elapsed": days_elapsed,
        "days_total": days_total,
        "spent_so_far": round(spent_so_far),
        "projected_total": projected,
        "last_month_total": round(last_month),
        "diff_pct": diff_pct,
        "top_growing_category": top_growing,
    }
