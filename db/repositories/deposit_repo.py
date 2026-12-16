from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.deposit import Deposit


class DepositRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self, user_id: int) -> list[Deposit]:
        result = await self.session.execute(
            select(Deposit).where(
                Deposit.user_id == user_id,
                Deposit.is_active == True,
            ).order_by(Deposit.opened_at.desc())
        )
        return list(result.scalars().all())

    async def get_by_id(self, deposit_id: int, user_id: int) -> Optional[Deposit]:
        result = await self.session.execute(
            select(Deposit).where(
                Deposit.id == deposit_id,
                Deposit.user_id == user_id,
                Deposit.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        user_id: int,
        bank_name: str,
        amount: float,
        rate: float,
        term_months: int,
        opened_at: date,
        currency: str = "UZS",
        note: Optional[str] = None,
    ) -> Deposit:
        deposit = Deposit(
            user_id=user_id,
            bank_name=bank_name,
            amount=amount,
            rate=rate,
            term_months=term_months,
            opened_at=opened_at,
            currency=currency,
            note=note,
        )
        self.session.add(deposit)
        await self.session.commit()
        await self.session.refresh(deposit)
        return deposit

    async def delete(self, deposit_id: int, user_id: int) -> bool:
        deposit = await self.get_by_id(deposit_id, user_id)
        if deposit:
            deposit.is_active = False
            await self.session.commit()
            return True
        return False
