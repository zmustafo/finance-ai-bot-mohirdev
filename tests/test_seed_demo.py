"""Демо-данные (scripts/seed_demo.py): итоги долгов прототипа, повторный запуск без дублей, записи других
пользователей на месте, отказ для чужой базы. База — своя finance_test_fresh из tests/conftest.py."""
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from core.services.debts import debt_totals
from core.utils.tz import today_tashkent
from db.models import Debt, DebtLink, Transaction, User
from scripts import seed_demo

DEMO = seed_demo.DEMO_USER_ID
OTHER_USER = 700000001  # вымышленный Telegram id другого пользователя
# Остатки прототипа: Азиз 200 000 + Тимур 2 000 000 − 500 000 сум и Тимур 100 $; Нодира 50 $, Камола 2 000 ₽
PROTOTYPE_TOTALS = {
    ("they_owe", "UZS"): Decimal("1700000"), ("they_owe", "USD"): Decimal("100"),
    ("i_owe", "USD"): Decimal("50"), ("i_owe", "RUB"): Decimal("2000"),
}


@pytest.fixture
def sessions(fresh_engine):
    return async_sessionmaker(fresh_engine, expire_on_commit=False)


async def totals(sessions) -> dict:
    async with sessions() as session:
        return await debt_totals(session, user_id=DEMO)


async def demo_rows(sessions) -> dict[str, int]:
    """Записи демо-пользователя по таблицам."""
    queries = {
        "users": select(func.count()).select_from(User).where(User.telegram_id == DEMO),
        "transactions": select(func.count()).select_from(Transaction).where(Transaction.user_id == DEMO),
        "debts": select(func.count()).select_from(Debt).where(Debt.user_id == DEMO),
        "debt_links": select(func.count()).select_from(DebtLink).join(Debt).where(Debt.user_id == DEMO),
    }
    async with sessions() as session:
        return {name: await session.scalar(query) for name, query in queries.items()}


@pytest.mark.anyio
async def test_seed_gives_prototype_totals_and_closes_jasur(fresh_db_url, sessions):
    """Долги записаны сервисом так, что итоги по валютам — как в прототипе, а долг Жасура возвращён полностью."""
    await seed_demo.seed(fresh_db_url)

    assert await totals(sessions) == PROTOTYPE_TOTALS
    async with sessions() as session:
        jasur = (await session.scalars(select(Debt).where(Debt.user_id == DEMO, Debt.person_name == "Жасур"))).all()
    assert [(debt.status, debt.paid_amount) for debt in jasur] == [("closed", Decimal("150000"))]


@pytest.mark.anyio
async def test_demo_user_opens_app_and_operations_are_this_month(fresh_db_url, sessions):
    """Пользователь зарегистрирован и прошёл онбординг; операции эндпоинта — текущего месяца, не позже дня запуска."""
    await seed_demo.seed(fresh_db_url)

    today = today_tashkent()
    async with sessions() as session:
        user = await session.scalar(select(User).where(User.telegram_id == DEMO))
        days = (await session.scalars(select(Transaction.date).where(
            Transaction.user_id == DEMO, Transaction.source == "mini_app"))).all()
    assert (user.first_name, user.lang, user.is_registered, user.onboarding_done) == ("Демо", "ru", True, True)
    assert 15 <= len(days) <= 25
    assert all(today.replace(day=1) <= day.date() <= today for day in days)


@pytest.mark.anyio
async def test_second_run_gives_same_state_and_keeps_other_users(fresh_db_url, sessions):
    """Повторный запуск — те же итоги и то же число записей, без дублей; запись другого пользователя на месте."""
    async with sessions() as session:
        session.add(Transaction(user_id=OTHER_USER, type="expense", amount=Decimal("1000"), currency="UZS",
                                category="Прочее"))
        await session.commit()

    await seed_demo.seed(fresh_db_url)
    first = (await totals(sessions), await demo_rows(sessions))
    await seed_demo.seed(fresh_db_url)

    # 21 операция месяца и по операции на каждую из 8 выдач и возвратов; у каждой выдачи и возврата — одна связь
    assert first == (PROTOTYPE_TOTALS, {"users": 1, "transactions": 29, "debts": 6, "debt_links": 8})
    assert (await totals(sessions), await demo_rows(sessions)) == first
    async with sessions() as session:
        other = await session.scalar(select(func.count()).select_from(Transaction)
                                     .where(Transaction.user_id == OTHER_USER))
    assert other == 1


@pytest.mark.anyio
@pytest.mark.parametrize("change", [{"host": "localhost"}, {"database": "finance_test"}])
async def test_refuses_other_host_or_database(fresh_db_url, sessions, change):
    """Чужой хост или имя базы — отказ до подключения; localhost ведёт в ту же базу — в ней ничего не появилось."""
    with pytest.raises(seed_demo.Refused):
        await seed_demo.seed(fresh_db_url.set(**change))

    assert await demo_rows(sessions) == {"users": 0, "transactions": 0, "debts": 0, "debt_links": 0}
