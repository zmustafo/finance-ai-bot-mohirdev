"""Сервис долгов (F1, F5, F13): долг, операция и связи пишутся вместе, одной транзакцией базы."""
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from api.routers.debts import _ACTION_MAP
from core.services import debts as service
from db.models import Transaction

USER = 700000001  # вымышленный Telegram id


@pytest.fixture
def sessions(fresh_engine):
    return async_sessionmaker(fresh_engine, expire_on_commit=False)


async def issue(sessions, **changes):
    """Выдача через сервис; по умолчанию Сардор должен мне 100 000 сум."""
    params = {"user_id": USER, "direction": "they_owe", "person_name": "Сардор",
              "amount": Decimal("100000"), "currency": "UZS", **changes}
    async with sessions() as session:
        return await service.issue_debt(session, **params)


async def fetch(engine, sql: str) -> list:
    async with engine.connect() as conn:
        return [tuple(row) for row in (await conn.execute(text(sql))).all()]


async def database(engine) -> dict[str, list]:
    """Все строки долгов, операций и связей — для сравнения «до и после»."""
    async with engine.connect() as conn:
        return {table: [tuple(row) for row in (await conn.execute(text(f"SELECT * FROM {table} ORDER BY id"))).all()]
                for table in ("debts", "transactions", "debt_links")}


async def assert_one_truth(engine) -> None:
    """Правило «одной правды» для всех долгов и операций базы (docs/ARCHITECTURE.md, раздел 3)."""
    debts = await fetch(engine, """
        SELECT d.id, d.amount, d.paid_amount, d.status,
               COALESCE(SUM(l.amount) FILTER (WHERE l.role = 'legacy'
                                              OR (l.role = 'repayment' AND t.is_active)), 0),
               COALESCE(SUM(l.amount) FILTER (WHERE l.role = 'issue'), 0)
          FROM debts d
          LEFT JOIN debt_links l ON l.debt_id = d.id
          LEFT JOIN transactions t ON t.id = l.transaction_id
         GROUP BY d.id""")
    for debt_id, amount, paid_amount, status, repaid, issued in debts:
        assert paid_amount == repaid, f"долг {debt_id}: paid_amount не равен сумме связей возвратов"
        assert issued == amount, f"долг {debt_id}: связь issue не на всю сумму"
        expected = "active" if repaid == 0 else "closed" if repaid == amount else "partial"
        assert status == expected, f"долг {debt_id}: статус {status}, а по связям — {expected}"
    operations = await fetch(engine, """
        SELECT t.id, t.amount, SUM(l.amount) FROM transactions t
          JOIN debt_links l ON l.transaction_id = t.id GROUP BY t.id""")
    for tx_id, amount, linked in operations:
        assert linked == amount, f"операция {tx_id}: сумма связей {linked}, а операции — {amount}"


@pytest.mark.anyio
@pytest.mark.parametrize("direction, action", [("they_owe", "give"), ("i_owe", "take")])
async def test_issue_writes_debt_operation_and_issue_link(sessions, fresh_engine, direction, action):
    """Защищает: выдача — документ долга, операция с именем человека, как у Mini App (_ACTION_MAP),
    и связь issue на всю сумму; срок и описание сохраняются."""
    debt = await issue(sessions, direction=direction, amount=Decimal("1500.50"), currency="USD",
                       due_date=datetime(2026, 12, 30), description="на ремонт")

    assert await fetch(fresh_engine, """
        SELECT id, user_id, direction, person_name, amount, paid_amount, currency, due_date,
               description, status, is_active FROM debts""") == [
        (debt.id, USER, direction, "Сардор", Decimal("1500.50"), Decimal("0.00"), "USD",
         datetime(2026, 12, 30), "на ремонт", "active", True)]
    [(tx_id, *operation)] = await fetch(fresh_engine, """
        SELECT id, user_id, type, source, category, person_name, amount, currency, description, is_active
          FROM transactions""")
    tx_type, source, category = _ACTION_MAP[action]
    assert operation == [USER, tx_type, source, category, "Сардор", Decimal("1500.50"), "USD", "на ремонт", True]
    assert await fetch(fresh_engine, "SELECT debt_id, transaction_id, role, amount FROM debt_links") == [
        (debt.id, tx_id, "issue", Decimal("1500.50"))]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_each_issue_is_a_new_debt(sessions, fresh_engine):
    """Защищает: вторая выдача тому же человеку — новый документ долга со своим сроком, а не прибавка к первому."""
    first = await issue(sessions, due_date=datetime(2026, 12, 20))
    second = await issue(sessions, amount=Decimal("50000"), due_date=datetime(2027, 1, 10))

    assert first.id != second.id
    assert await fetch(fresh_engine, "SELECT amount, due_date FROM debts ORDER BY id") == [
        (Decimal("100000.00"), datetime(2026, 12, 20)), (Decimal("50000.00"), datetime(2027, 1, 10))]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("value, stored", [
    (Decimal("0.01"), Decimal("0.01")), (Decimal("9999999999999.99"), Decimal("9999999999999.99")),
    (Decimal("1.230"), Decimal("1.23")), (7, Decimal("7.00")), ("15.5", Decimal("15.50")),
])
async def test_amount_within_numeric_15_2_is_accepted(sessions, fresh_engine, value, stored):
    """Защищает: границы суммы Numeric(15, 2) — копейка и 13 цифр до точки проходят без округления."""
    await issue(sessions, amount=value)
    assert await fetch(fresh_engine, "SELECT amount FROM debts") == [(stored,)]


BAD_INPUT = {
    "валюта EUR": {"currency": "EUR"},
    "валюта строчными": {"currency": "uzs"},
    "валюта пустая": {"currency": None},
    "направление чужое": {"direction": "they_owes"},
    "направление пустое": {"direction": ""},
    "сумма 0": {"amount": Decimal("0")},
    "сумма меньше 0": {"amount": Decimal("-5")},
    "три знака после точки": {"amount": Decimal("1.005")},
    "14 цифр до точки": {"amount": Decimal("10000000000000")},
    "не число": {"amount": "сто"},
    "NaN": {"amount": Decimal("NaN")},
    "бесконечность": {"amount": Decimal("Infinity")},
    "float": {"amount": 1.5},
    "True": {"amount": True},
    "имя пустое": {"person_name": ""},
    "имя из пробелов": {"person_name": "   "},
    "имя длиннее 200": {"person_name": "я" * 201},
    "имя не строка": {"person_name": None},
}


@pytest.mark.anyio
@pytest.mark.parametrize("bad", BAD_INPUT.values(), ids=BAD_INPUT.keys())
async def test_invalid_issue_is_refused_and_nothing_changes(sessions, fresh_engine, bad):
    """Защищает: неверная валюта, направление, сумма или имя — отказ с понятным текстом, в базе ничего не меняется."""
    await issue(sessions)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError):
        await issue(sessions, **bad)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_failure_writing_operation_rolls_back_new_debt(sessions, fresh_engine):
    """Защищает: сбой при записи операции откатывает всё действие — нет ни долга, ни операции, ни связи
    (бот v0.9.0 писал долг и операцию двумя commit, и сбой между ними оставлял долг без операции)."""
    def fail(*_):
        raise RuntimeError("сбой записи операции (тест)")

    event.listen(Transaction, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError):
            await issue(sessions)
    finally:
        event.remove(Transaction, "before_insert", fail)

    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}
