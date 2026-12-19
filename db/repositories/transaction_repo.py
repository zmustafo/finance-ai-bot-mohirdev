from datetime import datetime
from typing import Optional

from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.transaction import Transaction, TransactionType


class TransactionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Transaction:
        tx = Transaction(**kwargs)
        self.session.add(tx)
        await self.session.commit()
        await self.session.refresh(tx)
        return tx

    async def update(self, tx_id: int, user_id: int, **kwargs) -> Optional[Transaction]:
        tx = await self.get_by_id(tx_id, user_id)
        if not tx:
            return None
        for key, value in kwargs.items():
            setattr(tx, key, value)
        await self.session.commit()
        await self.session.refresh(tx)
        return tx

    async def get_by_id(self, tx_id: int, user_id: int) -> Optional[Transaction]:
        result = await self.session.execute(
            select(Transaction).where(
                Transaction.id == tx_id,
                Transaction.user_id == user_id,
                Transaction.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def get_all(
        self,
        user_id: int,
        limit: int = 20,
        offset: int = 0,
        type_filter: Optional[str] = None,
        category: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> list[Transaction]:
        filters = [Transaction.user_id == user_id, Transaction.is_active == True]
        if type_filter:
            filters.append(Transaction.type == type_filter)
        if category:
            filters.append(Transaction.category == category)
        if date_from:
            filters.append(Transaction.date >= date_from)
        if date_to:
            filters.append(Transaction.date <= date_to)

        result = await self.session.execute(
            select(Transaction)
            .where(and_(*filters))
            .order_by(Transaction.date.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def get_monthly_summary(self, user_id: int, year: int, month: int) -> dict:
        date_from = datetime(year, month, 1)
        if month == 12:
            date_to = datetime(year + 1, 1, 1)
        else:
            date_to = datetime(year, month + 1, 1)

        result = await self.session.execute(
            select(
                Transaction.type,
                Transaction.currency,
                func.sum(Transaction.amount).label("total"),
            )
            .where(
                Transaction.user_id == user_id,
                Transaction.is_active == True,
                Transaction.date >= date_from,
                Transaction.date < date_to,
                or_(Transaction.source.is_(None), ~Transaction.source.in_(self.DEBT_SOURCES)),
            )
            .group_by(Transaction.type, Transaction.currency)
        )
        rows = result.all()

        summary = {"income": {}, "expense": {}}
        for row in rows:
            summary[row.type][row.currency] = float(row.total)
        return summary

    # Источники транзакций, созданных автоматически (кредиты/долги)
    AUTO_SOURCES = ("credit_payment", "debt_given", "debt_taken", "debt_returned", "debt_paid")
    # Операции по долгам — не доход и не расход месяца (F6)
    DEBT_SOURCES = ("debt_given", "debt_taken", "debt_returned", "debt_paid")

    async def get_category_stats(self, user_id: int, year: int, month: int) -> list[dict]:
        date_from = datetime(year, month, 1)
        if month == 12:
            date_to = datetime(year + 1, 1, 1)
        else:
            date_to = datetime(year, month + 1, 1)

        result = await self.session.execute(
            select(
                Transaction.category,
                Transaction.currency,
                func.sum(Transaction.amount).label("total"),
            )
            .where(
                Transaction.user_id == user_id,
                Transaction.is_active == True,
                Transaction.type == TransactionType.EXPENSE,
                Transaction.date >= date_from,
                Transaction.date < date_to,
                or_(Transaction.source.is_(None), ~Transaction.source.in_(self.AUTO_SOURCES)),
            )
            .group_by(Transaction.category, Transaction.currency)
            .order_by(func.sum(Transaction.amount).desc())
        )
        return [{"category": r.category, "currency": r.currency, "total": float(r.total)} for r in result.all()]

    async def get_by_person(self, user_id: int, person_name: str) -> list:
        """Транзакции связанные с конкретным человеком (долги)."""
        result = await self.session.execute(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.is_active == True,
                Transaction.source.in_(self.AUTO_SOURCES),
                Transaction.person_name == person_name,
            ).order_by(Transaction.date.desc())
        )
        return list(result.scalars().all())

    async def get_all_for_report(
        self,
        user_id: int,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        type_filter: Optional[str] = None,
        categories: Optional[list[str]] = None,
    ) -> list[Transaction]:
        """Все транзакции за период без лимита, сортировка ASC (для бегущего баланса)."""
        filters = [Transaction.user_id == user_id, Transaction.is_active == True]
        if date_from:
            filters.append(Transaction.date >= date_from)
        if date_to:
            filters.append(Transaction.date <= date_to)
        if type_filter:
            filters.append(Transaction.type == type_filter)
        if categories:
            filters.append(Transaction.category.in_(categories))

        result = await self.session.execute(
            select(Transaction)
            .where(and_(*filters))
            .order_by(Transaction.date.asc())
        )
        return list(result.scalars().all())

    async def delete(self, tx_id: int, user_id: int) -> bool:
        tx = await self.get_by_id(tx_id, user_id)
        if tx:
            tx.is_active = False
            await self.session.commit()
            return True
        return False
