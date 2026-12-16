from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.goal import Goal


class GoalRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self, user_id: int) -> list[Goal]:
        result = await self.session.execute(
            select(Goal).where(
                Goal.user_id == user_id,
                Goal.is_active == True,
            ).order_by(Goal.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_by_id(self, goal_id: int, user_id: int) -> Optional[Goal]:
        result = await self.session.execute(
            select(Goal).where(
                Goal.id == goal_id,
                Goal.user_id == user_id,
                Goal.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, user_id: int, title: str, emoji: str, target: float,
                     currency: str = "UZS", deadline=None) -> Goal:
        goal = Goal(user_id=user_id, title=title, emoji=emoji,
                    target=target, currency=currency, deadline=deadline)
        self.session.add(goal)
        await self.session.commit()
        await self.session.refresh(goal)
        return goal

    async def add_savings(self, goal_id: int, user_id: int, amount: float) -> Optional[Goal]:
        goal = await self.get_by_id(goal_id, user_id)
        if not goal:
            return None
        goal.saved = float(goal.saved) + amount
        await self.session.commit()
        await self.session.refresh(goal)
        return goal

    async def delete(self, goal_id: int, user_id: int) -> bool:
        goal = await self.get_by_id(goal_id, user_id)
        if goal:
            goal.is_active = False
            await self.session.commit()
            return True
        return False
