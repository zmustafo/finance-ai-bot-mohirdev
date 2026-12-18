"""F6: доход и расход месяца (get_monthly_summary) — без операций по долгам. Этот итог показывают главная,
прогноз, GET /api/transactions/summary и отчёт бота."""
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from conftest import V090_DEBT_OPERATIONS
from core.services import debts as service
from core.utils.tz import now_tashkent
from db.repositories.transaction_repo import TransactionRepository

pytestmark = pytest.mark.anyio

USER = 700000300  # вымышленный Telegram id


@pytest.fixture
def sessions(fresh_engine):
    return async_sessionmaker(fresh_engine, expire_on_commit=False)


async def write(sessions, **fields) -> None:
    """Операция текущего месяца, как её пишут бот и Mini App: TransactionRepository.create."""
    async with sessions() as session:
        await TransactionRepository(session).create(user_id=USER, currency="UZS", date=now_tashkent(), **fields)


async def month(sessions) -> dict:
    now = now_tashkent()
    async with sessions() as session:
        return await TransactionRepository(session).get_monthly_summary(USER, now.year, now.month)


async def test_debts_through_service_do_not_change_month(sessions):
    """Защищает F6: выдача, получение и возвраты долгов через сервис не меняют доход и расход месяца."""
    await write(sessions, type="income", amount=5_000_000, category="Зарплата")
    await write(sessions, type="expense", amount=100_000, category="Еда и рестораны")
    before = await month(sessions)

    for operation, direction, person, amount, currency in (
            (service.issue_debt, "they_owe", "Азиз", "200000", "UZS"),
            (service.repay_debts, "they_owe", "Азиз", "50000", "UZS"),
            (service.issue_debt, "i_owe", "Бобур", "50", "USD"),
            (service.repay_debts, "i_owe", "Бобур", "20", "USD")):
        async with sessions() as session:
            await operation(session, user_id=USER, direction=direction, person_name=person,
                            amount=Decimal(amount), currency=currency)

    assert await month(sessions) == before


async def test_old_debt_operations_do_not_count(sessions):
    """Защищает F6: старые операции с источником долга — без документа долга, как их писали бот и Mini App
    до сервиса, — тоже не входят."""
    await write(sessions, type="income", amount=5_000_000, category="Зарплата")
    before = await month(sessions)

    for source, (kind, category) in V090_DEBT_OPERATIONS.items():
        await write(sessions, type=kind, amount=70_000, category=category, source=source, person_name="Сардор")

    assert await month(sessions) == before


async def test_credit_payment_stays_expense(sessions):
    """Защищает: платёж по кредиту — расход месяца; F6 убирает только долги."""
    await write(sessions, type="expense", amount=400_000, category="Кредит", source="credit_payment")

    assert await month(sessions) == {"income": {}, "expense": {"UZS": 400_000.0}}
