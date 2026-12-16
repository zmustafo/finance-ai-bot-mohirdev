from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.repositories.budget_repo import BudgetRepository

router = APIRouter()


class BudgetSet(BaseModel):
    category: str
    limit_amount: float


def _fmt(b) -> dict:
    return {
        "id": b.id,
        "category": b.category,
        "limit_amount": float(b.limit_amount),
        "created_at": b.created_at.isoformat(),
    }


@router.get("/")
async def list_budgets(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = BudgetRepository(db)
    budgets = await repo.get_all(user_id)
    return [_fmt(b) for b in budgets]


@router.post("/")
async def set_budget(
    body: BudgetSet,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    if body.limit_amount <= 0:
        raise HTTPException(status_code=400, detail="limit_amount must be positive")
    repo = BudgetRepository(db)
    budget = await repo.set_budget(user_id, body.category, body.limit_amount)
    return _fmt(budget)


@router.delete("/{category}")
async def delete_budget(
    category: str,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = BudgetRepository(db)
    deleted = await repo.delete(user_id, category)
    if not deleted:
        raise HTTPException(status_code=404, detail="Budget not found")
    return {"ok": True}
