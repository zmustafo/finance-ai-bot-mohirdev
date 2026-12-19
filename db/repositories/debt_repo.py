from typing import Optional

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.debt import Debt


class DebtRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Debt:
        debt = Debt(**kwargs)
        self.session.add(debt)
        await self.session.commit()
        await self.session.refresh(debt)
        return debt

    async def get_by_id(self, debt_id: int, user_id: int) -> Optional[Debt]:
        result = await self.session.execute(
            select(Debt).where(
                Debt.id == debt_id,
                Debt.user_id == user_id,
                Debt.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def get_all(self, user_id: int, status: Optional[str] = None) -> list[Debt]:
        filters = [Debt.user_id == user_id, Debt.is_active == True]
        if status == 'active':
            filters.append(or_(Debt.status == 'active', Debt.status == 'partial'))
        elif status == 'returned':
            filters.append(Debt.status == 'closed')
        result = await self.session.execute(
            select(Debt).where(and_(*filters)).order_by(Debt.due_date.asc())
        )
        return list(result.scalars().all())

    async def get_by_person(self, user_id: int, person_name: str) -> list[Debt]:
        result = await self.session.execute(
            select(Debt).where(
                Debt.user_id == user_id,
                Debt.is_active == True,
                Debt.person_name == person_name,
            ).order_by(Debt.created_at.desc())
        )
        return list(result.scalars().all())
