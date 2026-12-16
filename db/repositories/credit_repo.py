from datetime import timedelta
from typing import Optional

from core.utils.tz import now_tashkent

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.credit import Credit


class CreditRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Credit:
        credit = Credit(**kwargs)
        self.session.add(credit)
        await self.session.commit()
        await self.session.refresh(credit)
        return credit

    async def get_by_id(self, credit_id: int, user_id: int) -> Optional[Credit]:
        result = await self.session.execute(
            select(Credit).where(Credit.id == credit_id, Credit.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_all(self, user_id: int, active_only: bool = True) -> list[Credit]:
        filters = [Credit.user_id == user_id]
        if active_only:
            filters.append(Credit.is_active == True)
        result = await self.session.execute(
            select(Credit).where(*filters).order_by(Credit.next_payment_date.asc())
        )
        return list(result.scalars().all())

    async def get_due_soon(self, user_id: int, days: int = 3) -> list[Credit]:
        """Кредиты с платежом через N дней."""
        now = now_tashkent()
        target = now + timedelta(days=days)
        result = await self.session.execute(
            select(Credit).where(
                Credit.user_id == user_id,
                Credit.is_active == True,
                Credit.next_payment_date >= now,
                Credit.next_payment_date <= target,
            )
        )
        return list(result.scalars().all())

    async def add_payment(self, credit_id: int, user_id: int, amount: float) -> Optional[Credit]:
        credit = await self.get_by_id(credit_id, user_id)
        if not credit:
            return None
        credit.paid_amount = float(credit.paid_amount) + amount
        if credit.paid_amount >= float(credit.total_amount):
            credit.is_active = False
        else:
            # Следующий платёж через месяц
            if credit.next_payment_date:
                next_month = credit.next_payment_date.month % 12 + 1
                next_year = credit.next_payment_date.year + (1 if credit.next_payment_date.month == 12 else 0)
                credit.next_payment_date = credit.next_payment_date.replace(year=next_year, month=next_month)
        await self.session.commit()
        await self.session.refresh(credit)
        return credit

    async def delete(self, credit_id: int, user_id: int) -> bool:
        credit = await self.get_by_id(credit_id, user_id)
        if credit:
            credit.is_active = False
            await self.session.commit()
            return True
        return False
