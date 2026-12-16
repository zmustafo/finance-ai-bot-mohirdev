from datetime import datetime
from typing import Optional

from core.utils.tz import now_tashkent

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.repositories.credit_repo import CreditRepository
from db.repositories.transaction_repo import TransactionRepository

router = APIRouter()

_MAX_AMOUNT = 1_000_000_000_000  # 1 трлн UZS — покрывает крупные ипотеки


def _safe_parse_date(value: str | None, field_name: str) -> datetime | None:
    """Безопасный парсинг ISO-даты — возвращает 400 вместо 500 при кривом формате."""
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date format for '{field_name}'. Use ISO 8601.")


class CreditCreate(BaseModel):
    bank_name: str = Field(..., min_length=1, max_length=200)
    total_amount: float = Field(..., gt=0, le=_MAX_AMOUNT)
    currency: str = Field("UZS", max_length=10)
    monthly_payment: float | None = Field(None, gt=0, le=_MAX_AMOUNT)
    duration_months: int = Field(12, ge=1, le=600)   # от 1 мес до 50 лет
    interest_rate: float | None = Field(None, ge=0, le=200)  # % — не более 200%
    start_date: str | None = None
    next_payment_date: str | None = None
    description: str | None = Field(None, max_length=500)


class CreditPayBody(BaseModel):
    amount: float = Field(..., gt=0, le=_MAX_AMOUNT)


def _fmt(c) -> dict:
    return {
        "id": c.id,
        "bank_name": c.bank_name,
        "total_amount": float(c.total_amount),
        "paid_amount": float(c.paid_amount),
        "remaining": c.remaining_amount,
        "currency": c.currency,
        "monthly_payment": float(c.monthly_payment) if c.monthly_payment else None,
        "next_payment_date": c.next_payment_date.isoformat() if c.next_payment_date else None,
        "is_active": c.is_active,
        "description": c.description,
        "duration_months": c.duration_months,
        "interest_rate": float(c.interest_rate) if c.interest_rate else None,
    }


@router.get("/")
async def list_credits(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = CreditRepository(db)
    credits = await repo.get_all(user_id)
    return [_fmt(c) for c in credits]


@router.post("/")
async def create_credit(
    body: CreditCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = CreditRepository(db)
    now = now_tashkent()
    start = _safe_parse_date(body.start_date, "start_date") or now
    next_pay = _safe_parse_date(body.next_payment_date, "next_payment_date")
    if next_pay is None:
        next_month = start.month % 12 + 1
        next_year  = start.year + (1 if start.month == 12 else 0)
        next_pay   = start.replace(year=next_year, month=next_month, day=1)

    credit = await repo.create(
        user_id=user_id,
        bank_name=body.bank_name,
        total_amount=body.total_amount,
        currency=body.currency,
        monthly_payment=body.monthly_payment,
        duration_months=body.duration_months,
        interest_rate=body.interest_rate,
        start_date=start,
        next_payment_date=next_pay,
        description=body.description,
    )
    return _fmt(credit)


@router.post("/{credit_id}/pay")
async def pay_credit(
    credit_id: int,
    body: CreditPayBody,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = CreditRepository(db)
    credit = await repo.get_by_id(credit_id, user_id)
    if not credit:
        raise HTTPException(status_code=404, detail="Кредит не найден")

    # Обновляем кредит
    updated = await repo.add_payment(credit_id, user_id, body.amount)

    # Автоматически создаём расход в транзакциях
    tx_repo = TransactionRepository(db)
    await tx_repo.create(
        user_id=user_id,
        type="expense",
        amount=body.amount,
        currency=credit.currency,
        category="Кредит",
        description=f"Платёж по кредиту: {credit.bank_name}",
        source="credit_payment",
        date=now_tashkent(),
    )

    return _fmt(updated)


@router.delete("/{credit_id}")
async def delete_credit(
    credit_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = CreditRepository(db)
    deleted = await repo.delete(credit_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Кредит не найден")
    return {"deleted": True}
