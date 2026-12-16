from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.repositories.goal_repo import GoalRepository

router = APIRouter()


class GoalCreate(BaseModel):
    title: str
    emoji: str = "🎯"
    target: float
    currency: str = "UZS"
    deadline: Optional[str] = None


class AddSavingsBody(BaseModel):
    amount: float


def _fmt(g) -> dict:
    return {
        "id": g.id,
        "title": g.title,
        "emoji": g.emoji,
        "target": float(g.target),
        "saved": float(g.saved),
        "currency": g.currency,
        "deadline": g.deadline.isoformat() if g.deadline else None,
        "pct": g.pct,
        "created_at": g.created_at.isoformat(),
    }


@router.get("/")
async def list_goals(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = GoalRepository(db)
    goals = await repo.get_all(user_id)
    return [_fmt(g) for g in goals]


@router.post("/")
async def create_goal(
    body: GoalCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    deadline = None
    if body.deadline:
        try:
            deadline = date.fromisoformat(body.deadline)
        except ValueError:
            pass
    repo = GoalRepository(db)
    goal = await repo.create(
        user_id=user_id,
        title=body.title,
        emoji=body.emoji,
        target=body.target,
        currency=body.currency,
        deadline=deadline,
    )
    return _fmt(goal)


@router.post("/{goal_id}/add")
async def add_savings(
    goal_id: int,
    body: AddSavingsBody,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = GoalRepository(db)
    goal = await repo.add_savings(goal_id, user_id, body.amount)
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    return _fmt(goal)


@router.delete("/{goal_id}")
async def delete_goal(
    goal_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = GoalRepository(db)
    deleted = await repo.delete(goal_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"ok": True}
