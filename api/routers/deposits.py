from datetime import date
from typing import Optional

from core.utils.tz import today_tashkent

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.repositories.deposit_repo import DepositRepository

router = APIRouter()


class DepositCreate(BaseModel):
    bank_name: str
    amount: float
    currency: str = "UZS"
    rate: float
    term_months: int
    opened_at: str
    note: Optional[str] = None


def _fmt(d) -> dict:
    return {
        "id": d.id,
        "bank_name": d.bank_name,
        "amount": float(d.amount),
        "currency": d.currency,
        "rate": d.rate,
        "term_months": d.term_months,
        "opened_at": d.opened_at.isoformat(),
        "closes_at": d.closes_at.isoformat(),
        "interest_earned": round(d.interest_earned, 2),
        "total_at_end": round(d.total_at_end, 2),
        "note": d.note,
        "created_at": d.created_at.isoformat(),
    }


@router.get("/")
async def list_deposits(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = DepositRepository(db)
    deposits = await repo.get_all(user_id)
    return [_fmt(d) for d in deposits]


@router.post("/")
async def create_deposit(
    body: DepositCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    try:
        opened = date.fromisoformat(body.opened_at)
    except ValueError:
        opened = today_tashkent()

    repo = DepositRepository(db)
    deposit = await repo.create(
        user_id=user_id,
        bank_name=body.bank_name,
        amount=body.amount,
        rate=body.rate,
        term_months=body.term_months,
        opened_at=opened,
        currency=body.currency,
        note=body.note,
    )
    return _fmt(deposit)


@router.delete("/{deposit_id}")
async def delete_deposit(
    deposit_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = DepositRepository(db)
    deleted = await repo.delete(deposit_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Deposit not found")
    return {"ok": True}
