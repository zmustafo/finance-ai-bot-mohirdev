"""Сервис долгов (F1, F5, F13): долг, операция и связи пишутся вместе, одной транзакцией базы."""
import asyncio
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.routers.debts import _ACTION_MAP
from core.services import debts as service
from db.models import Debt, DebtLink, Transaction
from db.repositories.debt_repo import DebtRepository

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


async def repay(sessions, **changes):
    """Возврат через сервис; по умолчанию Сардор возвращает мне 30 000 сум."""
    params = {"user_id": USER, "direction": "they_owe", "person_name": "Сардор",
              "amount": Decimal("30000"), "currency": "UZS", **changes}
    async with sessions() as session:
        return await service.repay_debts(session, **params)


async def fetch(engine, sql: str) -> list:
    async with engine.connect() as conn:
        return [tuple(row) for row in (await conn.execute(text(sql))).all()]


async def database(engine) -> dict[str, list]:
    """Все строки долгов, операций и связей — для сравнения «до и после»."""
    async with engine.connect() as conn:
        return {table: [tuple(row) for row in (await conn.execute(text(f"SELECT * FROM {table} ORDER BY id"))).all()]
                for table in ("debts", "transactions", "debt_links")}


REPAID = """COALESCE(SUM(l.amount) FILTER (WHERE l.role = 'legacy' OR (l.role = 'repayment' AND t.is_active)), 0)"""


async def assert_one_truth(engine) -> None:
    """Правило «одной правды» для всех долгов и операций базы (docs/ARCHITECTURE.md, раздел 3) и итоги сервиса:
    по пользователю и по человеку — сумма остатков открытых долгов по направлению и валюте."""
    debts = await fetch(engine, f"""
        SELECT d.id, d.amount, d.paid_amount, d.status, count(l.id), {REPAID},
               COALESCE(SUM(l.amount) FILTER (WHERE l.role = 'issue'), 0)
          FROM debts d
          LEFT JOIN debt_links l ON l.debt_id = d.id
          LEFT JOIN transactions t ON t.id = l.transaction_id
         GROUP BY d.id""")
    for debt_id, amount, paid_amount, status, links, repaid, issued in debts:
        if (amount, status, links) == (0, "closed", 0):
            continue  # запись человека без долга (вид 4, create_person в api/routers/debts.py) — не долг
        assert paid_amount == repaid, f"долг {debt_id}: paid_amount не равен сумме связей возвратов"
        assert issued == amount, f"долг {debt_id}: связь issue не на всю сумму"
        expected = "active" if repaid == 0 else "closed" if repaid == amount else "partial"
        assert status == expected, f"долг {debt_id}: статус {status}, а по связям — {expected}"
    operations = await fetch(engine, """
        SELECT t.id, t.amount, SUM(l.amount) FROM transactions t
          JOIN debt_links l ON l.transaction_id = t.id GROUP BY t.id""")
    for tx_id, amount, linked in operations:
        assert linked == amount, f"операция {tx_id}: сумма связей {linked}, а операции — {amount}"

    expected: dict = {}  # остатки по связям, независимо от сервиса
    for user_id, person_name, direction, currency, remainder in await fetch(engine, f"""
            SELECT d.user_id, d.person_name, d.direction, d.currency, d.amount - {REPAID}
              FROM debts d
              LEFT JOIN debt_links l ON l.debt_id = d.id
              LEFT JOIN transactions t ON t.id = l.transaction_id
             WHERE d.is_active AND d.status IN ('active', 'partial')
             GROUP BY d.id"""):
        for key in ((user_id, None), (user_id, person_name)):
            totals = expected.setdefault(key, {})
            totals[direction, currency] = totals.get((direction, currency), 0) + remainder
    keys = {key for user_id, person_name in await fetch(engine, "SELECT user_id, person_name FROM debts")
            for key in ((user_id, None), (user_id, person_name))}
    async with AsyncSession(engine) as session:
        for user_id, person_name in keys:
            totals = await service.debt_totals(session, user_id=user_id, person_name=person_name)
            assert totals == expected.get((user_id, person_name), {}), f"итоги {user_id}, {person_name}: {totals}"


async def add_person(sessions, person_name: str, user_id: int = USER) -> Debt:
    """Запись человека без долга — так её пишет create_person в api/routers/debts.py (вид 4)."""
    async with sessions() as session:
        return await DebtRepository(session).create(user_id=user_id, direction="they_owe", person_name=person_name,
                                                    amount=0, currency="UZS", status="closed")


async def add_old_debt(sessions, currency: str, amount: Decimal) -> Debt:
    """Старый долг Сардора: строка debts, операция выдачи и связь issue на всю сумму — как их оставит перенос."""
    async with sessions() as session:
        debt = Debt(user_id=USER, direction="they_owe", person_name="Сардор", amount=amount, paid_amount=0,
                    currency=currency, status="active")
        operation = Transaction(user_id=USER, type="expense", amount=amount, currency=currency,
                                category="Долг выдан", source="debt_given", person_name="Сардор")
        session.add_all([debt, operation])
        await session.flush()
        session.add(DebtLink(debt_id=debt.id, transaction_id=operation.id, role="issue", amount=amount))
        await session.commit()
        return debt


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
@pytest.mark.parametrize("action", [issue, repay], ids=["выдача", "возврат"])
@pytest.mark.parametrize("bad", BAD_INPUT.values(), ids=BAD_INPUT.keys())
async def test_invalid_input_is_refused_and_nothing_changes(sessions, fresh_engine, action, bad):
    """Защищает: неверная валюта, направление, сумма или имя — отказ с понятным текстом, в базе ничего не меняется."""
    await issue(sessions)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError):
        await action(sessions, **bad)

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


async def links_of(engine, operation) -> list:
    return await fetch(engine, f"SELECT debt_id, role, amount FROM debt_links "
                               f"WHERE transaction_id = {operation.id} ORDER BY id")


@pytest.mark.anyio
async def test_one_truth_holds_after_every_action(sessions, fresh_engine):
    """Защищает: после каждой выдачи и каждого возврата paid_amount и статус каждого долга сходятся
    с его связями, а сумма связей каждой операции — с её суммой."""
    steps = [
        lambda: issue(sessions, amount=Decimal("100000")),
        lambda: issue(sessions, amount=Decimal("50000")),
        lambda: repay(sessions, amount=Decimal("30000")),
        lambda: repay(sessions, amount=Decimal("100000")),  # 70 000 закрывают первый долг, 30 000 — второму
        lambda: issue(sessions, direction="i_owe", person_name="Ольга", amount=Decimal("200"), currency="USD"),
        lambda: repay(sessions, direction="i_owe", person_name="Ольга", amount=Decimal("200"), currency="USD"),
        lambda: repay(sessions, amount=Decimal("20000")),
    ]
    for step in steps:
        await step()
        await assert_one_truth(fresh_engine)
    assert await fetch(fresh_engine, "SELECT status FROM debts") == [("closed",)] * 3


@pytest.mark.anyio
@pytest.mark.parametrize("direction, other_direction, action",
                         [("they_owe", "i_owe", "receive_return"), ("i_owe", "they_owe", "my_return")])
async def test_repayment_spreads_over_two_debts_oldest_first(sessions, fresh_engine, direction, other_direction, action):
    """Защищает: один возврат гасит несколько долгов человека в этой валюте и направлении — старый до конца,
    остаток следующему; это одна операция с именем человека, как у Mini App; чужие долги не трогает (F13)."""
    older = await issue(sessions, direction=direction, amount=Decimal("100000"))
    newer = await issue(sessions, direction=direction, amount=Decimal("50000"))
    others = [await issue(sessions, direction=direction, person_name="Камола"),
              await issue(sessions, direction=direction, currency="USD"),
              await issue(sessions, direction=other_direction),
              await issue(sessions, direction=direction, user_id=USER + 1)]

    operation = await repay(sessions, direction=direction, amount=Decimal("120000"))

    assert await links_of(fresh_engine, operation) == [(older.id, "repayment", Decimal("100000.00")),
                                                       (newer.id, "repayment", Decimal("20000.00"))]
    assert await fetch(fresh_engine, f"SELECT paid_amount, status FROM debts WHERE id IN ({older.id}, {newer.id}) "
                                     f"ORDER BY id") == [(Decimal("100000.00"), "closed"), (Decimal("20000.00"), "partial")]
    tx_type, source, category = _ACTION_MAP[action]
    assert await fetch(fresh_engine, f"SELECT type, source, category, person_name, amount, currency "
                                     f"FROM transactions WHERE id = {operation.id}") == [
        (tx_type, source, category, "Сардор", Decimal("120000.00"), "UZS")]
    other_ids = ", ".join(str(debt.id) for debt in others)
    assert await fetch(fresh_engine, f"SELECT DISTINCT paid_amount, status FROM debts WHERE id IN ({other_ids})") == [
        (Decimal("0.00"), "active")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_repayment_order_is_created_at_then_id(sessions, fresh_engine):
    """Защищает: порядок погашения — по дате записи долга, при равной дате — по номеру строки
    (F13; ДОПУЩЕНИЕ, вопрос 24)."""
    recorded_late = await issue(sessions)
    tie_first = await issue(sessions)
    tie_second = await issue(sessions)
    async with fresh_engine.begin() as conn:
        await conn.execute(text(f"UPDATE debts SET created_at = '2026-12-01 10:00' WHERE id = {recorded_late.id}"))
        await conn.execute(text(f"UPDATE debts SET created_at = '2026-11-01 10:00' "
                                f"WHERE id IN ({tie_first.id}, {tie_second.id})"))

    operation = await repay(sessions, amount=Decimal("150000"))

    assert await links_of(fresh_engine, operation) == [(tie_first.id, "repayment", Decimal("100000.00")),
                                                       (tie_second.id, "repayment", Decimal("50000.00"))]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("amount", [Decimal("150000.01"), Decimal("1000000")])
async def test_repayment_above_remainder_is_refused_and_nothing_changes(sessions, fresh_engine, amount):
    """Защищает: вернуть больше общего остатка нельзя — отказ с остатком в тексте, в базе ничего не меняется
    (ДОПУЩЕНИЕ, вопрос 28)."""
    await issue(sessions, amount=Decimal("100000"))
    await issue(sessions, amount=Decimal("50000"))
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="150000.00 UZS"):
        await repay(sessions, amount=amount)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_repayment_without_open_debt_is_refused(sessions, fresh_engine):
    """Защищает: закрытый долг не принимает новых возвратов, а у человека без долга возврат не записывается."""
    await issue(sessions)
    await repay(sessions, amount=Decimal("100000"))
    before = await database(fresh_engine)

    for person_name in ("Сардор", "Камола"):
        with pytest.raises(service.DebtServiceError):
            await repay(sessions, person_name=person_name, amount=Decimal("1"))

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_repayment_counts_legacy_link_of_old_debt(sessions, fresh_engine):
    """Защищает: часть старого долга, погашенная раньше без операции (связь legacy), входит в paid_amount
    и уменьшает остаток: вернуть можно только оставшееся."""
    debt = await issue(sessions, amount=Decimal("100000"))
    async with fresh_engine.begin() as conn:  # так связь оставит перенос старых записей (этап 1б)
        await conn.execute(text(f"INSERT INTO debt_links (debt_id, role, amount, created_at) "
                                f"VALUES ({debt.id}, 'legacy', 30000, now())"))
        await conn.execute(text(f"UPDATE debts SET paid_amount = 30000, status = 'partial' WHERE id = {debt.id}"))
    await assert_one_truth(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="70000.00"):
        await repay(sessions, amount=Decimal("70000.01"))
    await repay(sessions, amount=Decimal("70000"))

    assert await fetch(fresh_engine, "SELECT paid_amount, status FROM debts") == [(Decimal("100000.00"), "closed")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("model, write", [(Transaction, "before_insert"), (DebtLink, "before_insert"),
                                          (Debt, "before_update")], ids=["операция", "связь", "долг"])
async def test_failure_on_any_write_of_repayment_rolls_back_everything(sessions, fresh_engine, model, write):
    """Защищает: сбой на любой записи возврата — операции, связи или изменения долга — откатывает всё
    действие: нет ни операции, ни связей, долг прежний (бот v0.9.0 менял долг и писал операцию двумя commit)."""
    await issue(sessions)
    before = await database(fresh_engine)

    def fail(*_):
        raise RuntimeError("сбой записи (тест)")

    event.listen(model, write, fail)
    try:
        with pytest.raises(RuntimeError):
            await repay(sessions)
    finally:
        event.remove(model, write, fail)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_repayment_waits_for_debt_lock_and_counts_remainder_after_it(sessions, fresh_engine):
    """Защищает: возврат ждёт блокировку долга (SELECT … FOR UPDATE) и считает остаток после неё, поэтому
    два одновременных возврата не гасят один остаток дважды."""
    debt = await issue(sessions, amount=Decimal("100000"))
    async with fresh_engine.connect() as other:  # другое действие держит долг и гасит 70 000
        await other.execute(text(f"SELECT id FROM debts WHERE id = {debt.id} FOR UPDATE"))
        waiting = asyncio.create_task(repay(sessions, amount=Decimal("70000")))
        await asyncio.sleep(0.5)
        assert not waiting.done(), "возврат не ждал блокировку долга"
        await other.execute(text(f"INSERT INTO debt_links (debt_id, role, amount, created_at) "
                                 f"VALUES ({debt.id}, 'legacy', 70000, now())"))
        await other.execute(text(f"UPDATE debts SET paid_amount = 70000, status = 'partial' WHERE id = {debt.id}"))
        await other.commit()

        with pytest.raises(service.DebtServiceError, match="30000.00 UZS"):
            await waiting

    assert await fetch(fresh_engine, "SELECT count(*) FROM transactions") == [(1,)]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_totals_by_direction_and_currency_without_netting_or_conversion(sessions, fresh_engine):
    """Защищает: итог — остаток открытых долгов по направлению и валюте (F1, F5): валюты не складываются,
    встречные долги не зачитываются (вопрос 17), старый код валюты не из списка — своей строкой; закрытые
    и удалённые долги, запись человека без долга и чужие долги в итог не входят."""
    await issue(sessions, amount=Decimal("100000"))
    await repay(sessions, amount=Decimal("30000"))
    await issue(sessions, amount=Decimal("50000"))
    await issue(sessions, direction="i_owe", amount=Decimal("20000"))
    await issue(sessions, person_name="Ольга", amount=Decimal("200"), currency="USD")
    await add_old_debt(sessions, "EUR", Decimal("500"))
    await issue(sessions, person_name="Камола", amount=Decimal("40000"))
    await repay(sessions, person_name="Камола", amount=Decimal("40000"))
    deleted = await issue(sessions, person_name="Камола", amount=Decimal("1000"))
    async with fresh_engine.begin() as conn:  # так удаляет DELETE /api/debts/{id} в v0.9.0
        await conn.execute(text(f"UPDATE debts SET is_active = false WHERE id = {deleted.id}"))
    await add_person(sessions, "Нодира")
    await issue(sessions, user_id=USER + 1, amount=Decimal("999"))

    async with sessions() as session:
        assert await service.debt_totals(session, user_id=USER) == {
            ("they_owe", "UZS"): Decimal("120000.00"), ("i_owe", "UZS"): Decimal("20000.00"),
            ("they_owe", "USD"): Decimal("200.00"), ("they_owe", "EUR"): Decimal("500.00")}
        assert await service.debt_totals(session, user_id=USER, person_name="Сардор") == {
            ("they_owe", "UZS"): Decimal("120000.00"), ("i_owe", "UZS"): Decimal("20000.00"),
            ("they_owe", "EUR"): Decimal("500.00")}
        for person_name in ("Камола", "Нодира"):
            assert await service.debt_totals(session, user_id=USER, person_name=person_name) == {}
    await assert_one_truth(fresh_engine)
