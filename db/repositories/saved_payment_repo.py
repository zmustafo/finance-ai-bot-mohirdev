from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.saved_payment import SavedPayment


class SavedPaymentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self, user_id: int) -> list[SavedPayment]:
        result = await self.session.execute(
            select(SavedPayment)
            .where(SavedPayment.user_id == user_id, SavedPayment.is_active == True)
            .order_by(SavedPayment.due_day.asc())
        )
        return list(result.scalars().all())

    async def get_by_due_day(self, user_id: int, due_day: int) -> list[SavedPayment]:
        result = await self.session.execute(
            select(SavedPayment).where(
                SavedPayment.user_id == user_id,
                SavedPayment.is_active == True,
                SavedPayment.due_day == due_day,
            )
        )
        return list(result.scalars().all())

    async def get_all_users_by_due_day(self, due_day: int) -> list[SavedPayment]:
        """Все пользователи у которых due_day совпадает — для планировщика."""
        result = await self.session.execute(
            select(SavedPayment).where(
                SavedPayment.is_active == True,
                SavedPayment.due_day == due_day,
            )
        )
        return list(result.scalars().all())

    async def create(
        self,
        user_id: int,
        name: str,
        amount: float,
        category: str,
        due_day: int,
        note: Optional[str] = None,
    ) -> SavedPayment:
        payment = SavedPayment(
            user_id=user_id,
            name=name,
            amount=amount,
            category=category,
            due_day=max(1, min(31, due_day)),
            note=note,
        )
        self.session.add(payment)
        await self.session.commit()
        await self.session.refresh(payment)
        return payment

    async def delete(self, payment_id: int, user_id: int) -> bool:
        result = await self.session.execute(
            select(SavedPayment).where(
                SavedPayment.id == payment_id,
                SavedPayment.user_id == user_id,
                SavedPayment.is_active == True,
            )
        )
        payment = result.scalar_one_or_none()
        if payment:
            payment.is_active = False
            await self.session.commit()
            return True
        return False
