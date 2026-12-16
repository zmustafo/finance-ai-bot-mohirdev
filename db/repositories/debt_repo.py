from datetime import timedelta
from typing import Optional

from core.utils.tz import now_tashkent

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.debt import Debt, DebtStatus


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

    async def get_due_soon(self, user_id: int, days: int = 1) -> list[Debt]:
        """Долги со сроком через N дней (для напоминаний)."""
        now = now_tashkent()
        target = now + timedelta(days=days)
        result = await self.session.execute(
            select(Debt).where(
                Debt.user_id == user_id,
                Debt.is_active == True,
                Debt.status == DebtStatus.ACTIVE,
                Debt.due_date >= now,
                Debt.due_date <= target,
                Debt.reminder_sent == False,
            )
        )
        return list(result.scalars().all())

    async def mark_returned(self, debt_id: int, user_id: int, amount: Optional[float] = None) -> Optional[Debt]:
        debt = await self.get_by_id(debt_id, user_id)
        if not debt:
            return None
        if amount is None or amount >= float(debt.amount) - float(debt.paid_amount):
            debt.status = DebtStatus.CLOSED
            debt.paid_amount = debt.amount
        else:
            debt.paid_amount = float(debt.paid_amount) + amount
            debt.status = DebtStatus.PARTIAL
        await self.session.commit()
        await self.session.refresh(debt)
        return debt

    async def get_persons_summary(self, user_id: int) -> list[dict]:
        """Уникальные люди с суммарным балансом долгов."""
        result = await self.session.execute(
            select(Debt).where(
                Debt.user_id == user_id,
                Debt.is_active == True,
            ).order_by(Debt.created_at.desc())
        )
        debts = list(result.scalars().all())

        persons: dict[str, dict] = {}
        for d in debts:
            name = d.person_name
            if name not in persons:
                persons[name] = {
                    "person_name": name,
                    "they_owe": {},
                    "i_owe": {},
                    "total_count": 0,
                    "active_count": 0,
                }
            persons[name]["total_count"] += 1
            if d.status != "closed":
                persons[name]["active_count"] += 1
                remaining = float(d.amount) - float(d.paid_amount)
                cur = d.currency
                if d.direction == "they_owe":
                    persons[name]["they_owe"][cur] = persons[name]["they_owe"].get(cur, 0) + remaining
                else:
                    persons[name]["i_owe"][cur] = persons[name]["i_owe"].get(cur, 0) + remaining
        return list(persons.values())

    async def get_by_person(self, user_id: int, person_name: str) -> list[Debt]:
        result = await self.session.execute(
            select(Debt).where(
                Debt.user_id == user_id,
                Debt.is_active == True,
                Debt.person_name == person_name,
            ).order_by(Debt.created_at.desc())
        )
        return list(result.scalars().all())

    async def delete(self, debt_id: int, user_id: int) -> bool:
        debt = await self.get_by_id(debt_id, user_id)
        if debt:
            debt.is_active = False
            await self.session.commit()
            return True
        return False
