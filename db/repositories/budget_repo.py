from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.budget import Budget


class BudgetRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self, user_id: int) -> list[Budget]:
        result = await self.session.execute(
            select(Budget).where(
                Budget.user_id == user_id,
                Budget.is_active == True,
            ).order_by(Budget.category.asc())
        )
        return list(result.scalars().all())

    async def get_by_category(self, user_id: int, category: str) -> Optional[Budget]:
        result = await self.session.execute(
            select(Budget).where(
                Budget.user_id == user_id,
                Budget.category == category,
                Budget.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def set_budget(self, user_id: int, category: str, limit_amount: float) -> Budget:
        """Создаёт или обновляет лимит для категории."""
        existing = await self.get_by_category(user_id, category)
        if existing:
            existing.limit_amount = limit_amount
            await self.session.commit()
            await self.session.refresh(existing)
            return existing
        budget = Budget(user_id=user_id, category=category, limit_amount=limit_amount)
        self.session.add(budget)
        await self.session.commit()
        await self.session.refresh(budget)
        return budget

    async def delete(self, user_id: int, category: str) -> bool:
        budget = await self.get_by_category(user_id, category)
        if budget:
            budget.is_active = False
            await self.session.commit()
            return True
        return False

    async def update_alert_flag(self, budget_id: int, threshold: int, month_str: str) -> None:
        result = await self.session.execute(select(Budget).where(Budget.id == budget_id))
        budget = result.scalar_one_or_none()
        if not budget:
            return
        if threshold == 80:
            budget.alerted_80_month = month_str
        elif threshold == 100:
            budget.alerted_100_month = month_str
        await self.session.commit()

    async def get_all_users_budgets(self) -> list[Budget]:
        """Все активные бюджеты всех пользователей — для планировщика."""
        result = await self.session.execute(
            select(Budget).where(Budget.is_active == True)
        )
        return list(result.scalars().all())
