from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.repositories.saved_payment_repo import SavedPaymentRepository

router = APIRouter()


class SavedPaymentCreate(BaseModel):
    name: str
    amount: float
    category: str = "Прочее"
    due_day: int
    note: Optional[str] = None


def _fmt(p) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "amount": float(p.amount),
        "category": p.category,
        "due_day": p.due_day,
        "note": p.note,
        "created_at": p.created_at.isoformat(),
    }


@router.get("/")
async def list_saved_payments(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = SavedPaymentRepository(db)
    payments = await repo.get_all(user_id)
    return [_fmt(p) for p in payments]


@router.post("/")
async def create_saved_payment(
    body: SavedPaymentCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = SavedPaymentRepository(db)
    payment = await repo.create(
        user_id=user_id,
        name=body.name,
        amount=body.amount,
        category=body.category,
        due_day=body.due_day,
        note=body.note,
    )
    return _fmt(payment)


@router.delete("/{payment_id}")
async def delete_saved_payment(
    payment_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = SavedPaymentRepository(db)
    deleted = await repo.delete(payment_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Payment not found")
    return {"ok": True}
