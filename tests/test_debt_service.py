"""Сервис долгов (F1, F5, F13): долг, операция и связи пишутся вместе, одной транзакцией базы."""
import asyncio
import logging
import re
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.routers.debts import _ACTION_MAP
from core.services import debts as service
from core.utils.tz import now_tashkent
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
    (F13; вопрос 24, подтверждено владельцем 17.12)."""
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
    (вопрос 28, подтверждено владельцем 17.12)."""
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


async def close_person(sessions, **changes):
    """«Закрыть» весь остаток человека; по умолчанию — всё, что Сардор должен мне в сумах."""
    params = {"user_id": USER, "direction": "they_owe", "person_name": "Сардор", "currency": "UZS", **changes}
    async with sessions() as session:
        return await service.close_person_debts(session, **params)


async def close_debt(sessions, debt_id: int):
    async with sessions() as session:
        return await service.close_debt(session, user_id=USER, debt_id=debt_id)


async def add_legacy(engine, debt, amount: Decimal) -> None:
    """Часть долга, погашенная раньше без операции, — связь legacy, как её оставит перенос (этап 1б)."""
    async with engine.begin() as conn:
        await conn.execute(text(f"INSERT INTO debt_links (debt_id, role, amount, created_at) "
                                f"VALUES ({debt.id}, 'legacy', {amount}, now())"))
        await conn.execute(text(f"UPDATE debts SET paid_amount = paid_amount + {amount}, status = 'partial' "
                                f"WHERE id = {debt.id}"))


@contextmanager
def failing(model, write: str):
    """Сбой базы на записи этой модели (событие SQLAlchemy) — посреди действия сервиса."""
    def fail(*_):
        raise RuntimeError("сбой записи (тест)")

    event.listen(model, write, fail)
    try:
        yield
    finally:
        event.remove(model, write, fail)


@pytest.mark.anyio
@pytest.mark.parametrize("direction, other_direction, action",
                         [("they_owe", "i_owe", "receive_return"), ("i_owe", "they_owe", "my_return")])
async def test_close_person_debts_closes_every_open_debt_with_one_operation(sessions, fresh_engine, direction,
                                                                            other_direction, action):
    """Защищает: «Закрыть» весь остаток человека в этой валюте и направлении — одна операция возврата на весь
    остаток, связанная с каждым открытым долгом на его остаток, в том числе с частично погашенным и со связью
    legacy; все закрыты, уже закрытый и чужие долги не тронуты (F13, F17; вопрос 24)."""
    closed = await issue(sessions, direction=direction, amount=Decimal("10000"))
    await repay(sessions, direction=direction, amount=Decimal("10000"))
    partly = await issue(sessions, direction=direction, amount=Decimal("50000"))
    await repay(sessions, direction=direction, amount=Decimal("20000"))
    untouched = await issue(sessions, direction=direction, amount=Decimal("100000"))
    old = await issue(sessions, direction=direction, amount=Decimal("80000"))
    await add_legacy(fresh_engine, old, Decimal("30000"))
    others = ", ".join(str(debt.id) for debt in [
        await issue(sessions, direction=direction, person_name="Камола"),
        await issue(sessions, direction=direction, currency="USD"),
        await issue(sessions, direction=other_direction),
        await issue(sessions, direction=direction, user_id=USER + 1)])
    others_before = await fetch(fresh_engine, f"SELECT * FROM debts WHERE id IN ({others}) ORDER BY id")

    operation = await close_person(sessions, direction=direction)

    assert await links_of(fresh_engine, operation) == [(partly.id, "repayment", Decimal("30000.00")),
                                                       (untouched.id, "repayment", Decimal("100000.00")),
                                                       (old.id, "repayment", Decimal("50000.00"))]
    tx_type, source, category = _ACTION_MAP[action]
    assert await fetch(fresh_engine, f"SELECT type, source, category, person_name, amount, currency "
                                     f"FROM transactions WHERE id = {operation.id}") == [
        (tx_type, source, category, "Сардор", Decimal("180000.00"), "UZS")]
    assert await fetch(fresh_engine, f"SELECT DISTINCT status FROM debts "
                                     f"WHERE id IN ({closed.id}, {partly.id}, {untouched.id}, {old.id})") == [("closed",)]
    assert await fetch(fresh_engine, f"SELECT * FROM debts WHERE id IN ({others}) ORDER BY id") == others_before
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_close_debt_closes_only_this_debt(sessions, fresh_engine):
    """Защищает: «Закрыть» один долг по номеру — одна операция возврата на его остаток с учётом связи legacy;
    другие долги человека не тронуты (вариант вопроса 24)."""
    older = await issue(sessions, amount=Decimal("100000"))
    newer = await issue(sessions, amount=Decimal("50000"))
    await add_legacy(fresh_engine, newer, Decimal("10000"))

    operation = await close_debt(sessions, newer.id)

    assert await links_of(fresh_engine, operation) == [(newer.id, "repayment", Decimal("40000.00"))]
    assert await fetch(fresh_engine, "SELECT id, paid_amount, status FROM debts ORDER BY id") == [
        (older.id, Decimal("0.00"), "active"), (newer.id, Decimal("50000.00"), "closed")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_close_with_nothing_to_close_is_refused_and_nothing_changes(sessions, fresh_engine):
    """Защищает: закрывать нечего — закрытый долг, запись человека без долга, номер, которого нет, человек без
    открытых долгов в этой валюте и направлении — отказ, в базе ничего не меняется."""
    debt = await issue(sessions)
    await repay(sessions, amount=Decimal("100000"))
    person = await add_person(sessions, "Нодира")
    await issue(sessions, currency="USD")
    before = await database(fresh_engine)

    for attempt in (lambda: close_debt(sessions, debt.id), lambda: close_debt(sessions, person.id),
                    lambda: close_debt(sessions, 10 ** 6), lambda: close_person(sessions),
                    lambda: close_person(sessions, person_name="Нодира"), lambda: close_person(sessions, direction="i_owe")):
        with pytest.raises(service.DebtServiceError):
            await attempt()

    assert await database(fresh_engine) == before


# Неверный ввод «Закрыть» по человеку: суммы у него нет, а код EUR старого долга он принимает (вопрос 41)
CLOSE_BAD_INPUT = {name: bad for name, bad in BAD_INPUT.items() if "amount" not in bad and name != "валюта EUR"}


@pytest.mark.anyio
@pytest.mark.parametrize("bad", CLOSE_BAD_INPUT.values(), ids=CLOSE_BAD_INPUT.keys())
async def test_close_person_with_invalid_input_is_refused(sessions, fresh_engine, bad):
    """Защищает: «Закрыть» по человеку проверяет ввод, как возврат: код валюты строчными или пустой, направление,
    имя — отказ, хотя старый долг в EUR есть; в базе ничего не меняется. «Закрыть» в EUR — отдельный тест
    (вопрос 41)."""
    await issue(sessions)
    await add_old_debt(sessions, "EUR", Decimal("500"))
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError):
        await close_person(sessions, **bad)

    assert await database(fresh_engine) == before


@contextmanager
def statements(engine):
    """SQL-запросы, ушедшие в базу через этот движок, пока открыт блок."""
    sent = []

    def remember(_conn, _cursor, statement, *_):
        sent.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", remember)
    try:
        yield sent
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", remember)


def unfiltered(statement: str) -> set[str]:
    """Таблицы debts и transactions, которые запрос читает без условия «<таблица>.user_id = …»: колонка user_id
    в списке выборки — не условие (пункт приёмки 19.12)."""
    read = set(re.findall(r"\b(?:FROM|JOIN) (debts|transactions)\b", statement))
    return read - set(re.findall(r"\b(debts|transactions)\.user_id = ", statement))


@pytest.mark.anyio
async def test_old_debt_is_repaid_and_closed_in_its_own_currency(sessions, fresh_engine):
    """Защищает вопрос 41: старый долг с кодом валюты не из списка гасится в своей валюте — возврат части
    проходит, операция в его валюте; «Закрыть» по человеку закрывает остаток в ней же (ДОПУЩЕНИЕ записи
    «Вопрос 41: …», 17.12). Новый долг с таким кодом не выдаётся: новый ввод — только UZS, USD, RUB."""
    old = await add_old_debt(sessions, "EUR", Decimal("500"))

    repayment = await repay(sessions, amount=Decimal("200"), currency="EUR")

    assert await links_of(fresh_engine, repayment) == [(old.id, "repayment", Decimal("200.00"))]
    assert await fetch(fresh_engine, f"SELECT paid_amount, status FROM debts WHERE id = {old.id}") == [
        (Decimal("200.00"), "partial")]
    await assert_one_truth(fresh_engine)

    closing = await close_person(sessions, currency="EUR")

    assert await links_of(fresh_engine, closing) == [(old.id, "repayment", Decimal("300.00"))]
    assert await fetch(fresh_engine, f"SELECT paid_amount, status FROM debts WHERE id = {old.id}") == [
        (Decimal("500.00"), "closed")]
    assert await fetch(fresh_engine, f"SELECT source, amount, currency FROM transactions "
                                     f"WHERE id IN ({repayment.id}, {closing.id}) ORDER BY id") == [
        ("debt_returned", Decimal("200.00"), "EUR"), ("debt_returned", Decimal("300.00"), "EUR")]
    await assert_one_truth(fresh_engine)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="Валюта — одна из"):
        await issue(sessions, currency="EUR")

    assert await database(fresh_engine) == before


NO_OPEN_DEBT_IN_CODE = {  # у Сардора открыты старый долг «мне должны» в EUR и долг в UZS
    "другое направление": {"currency": "EUR", "direction": "i_owe"},
    "другой человек": {"currency": "EUR", "person_name": "Камола"},
    "другой пользователь": {"currency": "EUR", "user_id": USER + 1},
    "код строчными": {"currency": "eur"},
    "код из списка строчными": {"currency": "uzs"},
}
NOT_A_CODE = {"код не строка": None, "код пустой": "", "код из пробелов": "   "}  # отказ до запроса к базе


@pytest.mark.anyio
@pytest.mark.parametrize("action", [repay, close_person], ids=["возврат", "закрыть всё у человека"])
async def test_code_outside_list_without_open_debt_in_it_is_refused(sessions, fresh_engine, action):
    """Защищает вопрос 41: код не из списка возврат и «Закрыть» принимают, только если у человека открыт долг
    с этим кодом в этом направлении. Иначе — прежний отказ «Валюта — одна из …», а не «Возврат больше остатка»
    или «Закрывать нечего»: другое направление, человек или пользователь, код строчными, старый долг уже закрыт;
    код не строка, пустой или из пробелов — отказ до первого запроса к базе. В базе ничего не меняется."""
    await add_old_debt(sessions, "EUR", Decimal("500"))
    await issue(sessions)
    before = await database(fresh_engine)

    with statements(fresh_engine) as checked:
        for bad in NO_OPEN_DEBT_IN_CODE.values():
            with pytest.raises(service.DebtServiceError, match="Валюта — одна из"):
                await action(sessions, **bad)
    with statements(fresh_engine) as unchecked:
        for code in NOT_A_CODE.values():
            with pytest.raises(service.DebtServiceError, match="Валюта — одна из"):
                await action(sessions, currency=code)
    assert checked and not unchecked  # код сверяют с долгами в базе; не строку, пустой код и пробелы — нет
    assert await database(fresh_engine) == before

    await close_person(sessions, currency="EUR")  # старый долг закрыт: открытого долга в EUR больше нет
    closed = await database(fresh_engine)
    with pytest.raises(service.DebtServiceError, match="Валюта — одна из"):
        await action(sessions, currency="EUR")
    assert await database(fresh_engine) == closed
    await assert_one_truth(fresh_engine)


async def cancel(sessions, operation_id: int):
    async with sessions() as session:
        return await service.cancel_operation(session, user_id=USER, transaction_id=operation_id)


async def edit(sessions, operation_id: int, **changes):
    async with sessions() as session:
        return await service.edit_operation(session, user_id=USER, transaction_id=operation_id, **changes)


async def delete(sessions, operation_id: int):
    async with sessions() as session:
        return await service.delete_operation(session, user_id=USER, transaction_id=operation_id)


async def delete_debt(sessions, debt_id: int):
    async with sessions() as session:
        return await service.delete_debt(session, user_id=USER, debt_id=debt_id)


async def delete_person(sessions, person_name: str):
    async with sessions() as session:
        return await service.delete_person(session, user_id=USER, person_name=person_name)


async def issue_operation(engine, debt) -> int:
    """Номер операции выдачи долга — по его связи issue."""
    [(operation_id,)] = await fetch(engine, f"SELECT transaction_id FROM debt_links "
                                            f"WHERE debt_id = {debt.id} AND role = 'issue'")
    return operation_id


async def add_expense(sessions) -> Transaction:
    """Обычный расход без связи с долгом."""
    async with sessions() as session:
        operation = Transaction(user_id=USER, type="expense", amount=Decimal("5000"), currency="UZS", category="Еда")
        session.add(operation)
        await session.commit()
        return operation


NOT_MINE = {  # действие от имени USER над записями USER + 1
    "закрыть чужой долг": lambda sessions, records: close_debt(sessions, records["debt"]),
    "отменить чужой возврат": lambda sessions, records: cancel(sessions, records["repayment"]),
    "править чужую операцию": lambda sessions, records: edit(sessions, records["repayment"], description="мой"),
    "удалить чужой возврат": lambda sessions, records: delete(sessions, records["repayment"]),
    "удалить чужую выдачу": lambda sessions, records: delete(sessions, records["issue"]),
    "удалить чужой долг": lambda sessions, records: delete_debt(sessions, records["debt"]),
}


@pytest.mark.anyio
@pytest.mark.parametrize("action", NOT_MINE.values(), ids=NOT_MINE.keys())
async def test_someone_elses_debt_or_operation_is_not_found_and_nothing_changes(sessions, fresh_engine, action):
    """Защищает: сервис трогает только записи своего пользователя — чужой долг или операция для него
    «не найдены», в базе ничего не меняется."""
    debt = await issue(sessions, user_id=USER + 1)
    repayment = await repay(sessions, user_id=USER + 1)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="не найден"):
        await action(sessions, {"debt": debt.id, "issue": await issue_operation(fresh_engine, debt),
                                "repayment": repayment.id})

    assert await database(fresh_engine) == before


CLOSE = {  # «Закрыть» оба варианта вопроса 24: весь остаток человека или один долг по номеру
    "человек": lambda sessions, debt: close_person(sessions),
    "долг": lambda sessions, debt: close_debt(sessions, debt.id),
}


@pytest.mark.anyio
@pytest.mark.parametrize("model, write", [(Transaction, "before_insert"), (DebtLink, "before_insert"),
                                          (Debt, "before_update")], ids=["операция", "связь", "долг"])
@pytest.mark.parametrize("close", CLOSE.values(), ids=CLOSE.keys())
async def test_failure_during_close_rolls_back_everything(sessions, fresh_engine, close, model, write):
    """Защищает: сбой на любой записи «Закрыть» — операции, связи или изменения долга — откатывает всё действие."""
    debt = await issue(sessions)
    await repay(sessions)
    before = await database(fresh_engine)

    with failing(model, write), pytest.raises(RuntimeError):
        await close(sessions, debt)

    assert await database(fresh_engine) == before


async def while_held(engine, first, second) -> asyncio.Task:
    """Первое действие доходит до commit и держит свои блокировки, второе запускается и должно его ждать; потом
    первое завершается. Возвращает задачу второго действия: её результат или отказ — уже после первого."""
    reached, gate = asyncio.Event(), asyncio.Event()

    class HeldSession(AsyncSession):  # первое действие держит блокировки, пока тест не откроет gate
        async def commit(self):
            reached.set()
            await gate.wait()
            await super().commit()

    held = asyncio.create_task(first(async_sessionmaker(engine, class_=HeldSession)))
    try:
        await asyncio.wait_for(reached.wait(), 10)
        waiting = asyncio.create_task(second())
        await asyncio.sleep(0.5)
        assert not waiting.done(), "второе действие не ждало первое"
    finally:
        gate.set()
        await held
    return waiting


@pytest.mark.anyio
@pytest.mark.parametrize("close", CLOSE.values(), ids=CLOSE.keys())
async def test_close_waits_for_repayment_in_progress_and_closes_only_the_rest(sessions, fresh_engine, close):
    """Защищает: «Закрыть» — весь остаток человека или один долг по номеру — и возврат в одно время: «Закрыть»
    ждёт, пока возврат держит долг (SELECT … FOR UPDATE), и закрывает только оставшееся: долг не гасится дважды."""
    debt = await issue(sessions, amount=Decimal("100000"))

    closing = await while_held(fresh_engine, lambda held: repay(held, amount=Decimal("30000")),
                               lambda: close(sessions, debt))
    operation = await closing

    assert await links_of(fresh_engine, operation) == [(debt.id, "repayment", Decimal("70000.00"))]
    assert await fetch(fresh_engine, "SELECT paid_amount, status FROM debts") == [(Decimal("100000.00"), "closed")]
    await assert_one_truth(fresh_engine)


async def debts_state(engine) -> list:
    return await fetch(engine, "SELECT id, paid_amount, status FROM debts ORDER BY id")


@pytest.mark.anyio
async def test_cancel_close_restores_every_debt(sessions, fresh_engine):
    """Защищает: «Отменить» после «Закрыть» на нескольких долгах — операция снята (is_active = false), её связи
    остались, но не считаются: остатки и статусы всех долгов — как до «Закрыть» (F17)."""
    await issue(sessions, amount=Decimal("50000"))
    await repay(sessions, amount=Decimal("20000"))
    await issue(sessions, amount=Decimal("100000"))
    old = await issue(sessions, amount=Decimal("80000"))
    await add_legacy(fresh_engine, old, Decimal("30000"))
    before = await debts_state(fresh_engine)
    operation = await close_person(sessions)

    await cancel(sessions, operation.id)

    assert await debts_state(fresh_engine) == before
    assert await fetch(fresh_engine, f"SELECT is_active FROM transactions WHERE id = {operation.id}") == [(False,)]
    assert len(await links_of(fresh_engine, operation)) == 3
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_cancel_partial_repayment_restores_both_debts(sessions, fresh_engine):
    """Защищает: «Отменить» возврат части, разложенный на два долга, — оба долга снова как до возврата."""
    await issue(sessions, amount=Decimal("100000"))
    await issue(sessions, amount=Decimal("50000"))
    before = await debts_state(fresh_engine)
    operation = await repay(sessions, amount=Decimal("120000"))

    await cancel(sessions, operation.id)

    assert await debts_state(fresh_engine) == before
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_cancel_is_refused_for_cancelled_issue_and_unlinked_operation(sessions, fresh_engine):
    """Защищает: отменить можно только действующий возврат — повторная отмена, отмена выдачи и операции без
    связи с долгом — отказ, в базе ничего не меняется."""
    debt = await issue(sessions)
    repayment = await repay(sessions)
    await cancel(sessions, repayment.id)
    unlinked = await add_expense(sessions)
    before = await database(fresh_engine)

    for operation_id in (repayment.id, await issue_operation(fresh_engine, debt), unlinked.id):
        with pytest.raises(service.DebtServiceError):
            await cancel(sessions, operation_id)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("model", [Transaction, Debt], ids=["операция", "долг"])
async def test_failure_during_cancel_rolls_back_everything(sessions, fresh_engine, model):
    """Защищает: сбой посреди «Отменить» — при снятии операции или пересчёте долга — откатывает всё действие:
    операция действует, долг прежний."""
    await issue(sessions)
    operation = await repay(sessions)
    before = await database(fresh_engine)

    with failing(model, "before_update"), pytest.raises(RuntimeError):
        await cancel(sessions, operation.id)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_edit_repayment_amount_reallocates_oldest_first(sessions, fresh_engine):
    """Защищает: новая сумма возврата раскладывается заново, остаток — без этой операции (F19): больше — на два
    долга, сначала старый; меньше — новый долг снова без возвратов, старый частично погашен."""
    older = await issue(sessions, amount=Decimal("100000"))
    newer = await issue(sessions, amount=Decimal("50000"))
    operation = await repay(sessions, amount=Decimal("30000"))

    await edit(sessions, operation.id, amount=Decimal("120000"))
    assert await links_of(fresh_engine, operation) == [(older.id, "repayment", Decimal("100000.00")),
                                                       (newer.id, "repayment", Decimal("20000.00"))]
    await assert_one_truth(fresh_engine)

    await edit(sessions, operation.id, amount=Decimal("40000"))
    assert await links_of(fresh_engine, operation) == [(older.id, "repayment", Decimal("40000.00"))]
    assert await debts_state(fresh_engine) == [(older.id, Decimal("40000.00"), "partial"),
                                               (newer.id, Decimal("0.00"), "active")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_edit_reduces_repayment_that_closed_debt(sessions, fresh_engine):
    """Защищает: уменьшить возврат, который закрыл долг, — долг снова частично погашен: в раскладку входят и долги,
    закрытые этой операцией (статус не фильтр), а запись человека без долга не входит и не меняется (F19)."""
    person = await add_person(sessions, "Сардор")
    debt = await issue(sessions, amount=Decimal("100000"))
    operation = await repay(sessions, amount=Decimal("100000"))

    await edit(sessions, operation.id, amount=Decimal("60000"))

    assert await links_of(fresh_engine, operation) == [(debt.id, "repayment", Decimal("60000.00"))]
    assert await debts_state(fresh_engine) == [(person.id, Decimal("0.00"), "closed"),
                                               (debt.id, Decimal("60000.00"), "partial")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_edit_repayment_does_not_allocate_to_hidden_debt(sessions, fresh_engine):
    """Защищает: новая сумма возврата раскладывается только по не удалённым долгам (F19). Долг, который скрыл старый
    маршрут DELETE /api/debts/{id} — он не проверяет возвраты, — теряет связь с этой операцией и только
    пересчитывается: возврат не уходит в удалённый долг, остаток видимого долга верен (вопрос 42)."""
    hidden = await issue(sessions, amount=Decimal("100000"))
    other = await issue(sessions, amount=Decimal("50000"))
    operation = await repay(sessions, amount=Decimal("120000"))
    async with fresh_engine.begin() as conn:  # так удаляет DELETE /api/debts/{id} в v0.9.0
        await conn.execute(text(f"UPDATE debts SET is_active = false WHERE id = {hidden.id}"))

    await edit(sessions, operation.id, amount=Decimal("30000"))

    assert await links_of(fresh_engine, operation) == [(other.id, "repayment", Decimal("30000.00"))]
    assert await debts_state(fresh_engine) == [(hidden.id, Decimal("0.00"), "active"),
                                               (other.id, Decimal("30000.00"), "partial")]
    async with sessions() as session:
        assert await service.debt_totals(session, user_id=USER) == {("they_owe", "UZS"): Decimal("20000.00")}
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_edit_repayment_above_remainder_is_refused_and_nothing_changes(sessions, fresh_engine):
    """Защищает: новая сумма возврата больше остатка без этой операции — отказ с остатком в тексте, в базе ничего
    не меняется, старые связи на месте (F19; вопрос 28)."""
    await issue(sessions, amount=Decimal("100000"))
    await issue(sessions, amount=Decimal("50000"))
    operation = await repay(sessions, amount=Decimal("30000"))
    await repay(sessions, amount=Decimal("20000"))
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="130000.00 UZS"):
        await edit(sessions, operation.id, amount=Decimal("130000.01"))

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_edit_issue_amount_changes_debt_but_not_below_repaid(sessions, fresh_engine):
    """Защищает: новая сумма выдачи меняет сумму долга и связь issue, статус — по погашенному; ниже погашенного —
    отказ с погашенной суммой в тексте, в базе ничего не меняется (F19)."""
    debt = await issue(sessions, amount=Decimal("100000"))
    await repay(sessions, amount=Decimal("30000"))
    operation_id = await issue_operation(fresh_engine, debt)

    await edit(sessions, operation_id, amount=Decimal("150000"))
    assert await fetch(fresh_engine, "SELECT amount, paid_amount, status FROM debts") == [
        (Decimal("150000.00"), Decimal("30000.00"), "partial")]
    await edit(sessions, operation_id, amount=Decimal("30000"))
    assert await fetch(fresh_engine, "SELECT amount, paid_amount, status FROM debts") == [
        (Decimal("30000.00"), Decimal("30000.00"), "closed")]
    await assert_one_truth(fresh_engine)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="30000.00 UZS"):
        await edit(sessions, operation_id, amount=Decimal("29999.99"))

    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("change", [{"type": "expense"}, {"currency": "USD"},
                                    {"type": "expense", "amount": Decimal("1000")}],
                         ids=["тип", "валюта", "тип и сумма"])
async def test_edit_type_or_currency_is_refused(sessions, fresh_engine, change):
    """Защищает: смена типа или валюты операции, связанной с долгом, — отказ (в API этапа 2 — ответ 409), в базе
    ничего не меняется (F19)."""
    await issue(sessions)
    operation = await repay(sessions)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="Тип и валюту"):
        await edit(sessions, operation.id, **change)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_edit_date_description_and_category_keep_debts(sessions, fresh_engine):
    """Защищает: дата, описание и категория связанной операции правятся, тип и валюта без изменения правке
    не мешают; долги и связи не меняются (F19)."""
    await issue(sessions)
    operation = await repay(sessions)
    before = await database(fresh_engine)

    await edit(sessions, operation.id, type="income", currency="UZS", category="Возврат", description="наличными",
               date=datetime(2026, 12, 16))

    assert await fetch(fresh_engine, f"SELECT category, description, date FROM transactions "
                                     f"WHERE id = {operation.id}") == [("Возврат", "наличными", datetime(2026, 12, 16))]
    after = await database(fresh_engine)
    assert (after["debts"], after["debt_links"]) == (before["debts"], before["debt_links"])


@pytest.mark.anyio
async def test_edit_is_refused_for_unlinked_operation_other_fields_and_bad_amount(sessions, fresh_engine):
    """Защищает: операцию без связи с долгом сервис не правит (её правит маршрут, как раньше); поле не из правки
    операции и неверная сумма — отказ до записи; в базе ничего не меняется."""
    await issue(sessions)
    operation = await repay(sessions)
    unlinked = await add_expense(sessions)
    before = await database(fresh_engine)

    for operation_id, change in [(unlinked.id, {"description": "обед"}), (operation.id, {"person_name": "Камола"}),
                                 (operation.id, {"is_active": False}), (operation.id, {"amount": 1.5}),
                                 (operation.id, {"amount": Decimal("0")}), (operation.id, {"amount": Decimal("1.005")})]:
        with pytest.raises(service.DebtServiceError):
            await edit(sessions, operation_id, **change)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("target, model, write", [("возврат", DebtLink, "before_insert"), ("возврат", Debt, "before_update"),
                                                  ("выдача", Debt, "before_update")],
                         ids=["возврат-связь", "возврат-долг", "выдача-долг"])
async def test_failure_during_edit_rolls_back_everything(sessions, fresh_engine, target, model, write):
    """Защищает: сбой посреди правки суммы — после удаления старых связей или правки операции — откатывает всё
    действие: связи, сумма операции и долги прежние."""
    debt = await issue(sessions, amount=Decimal("100000"))
    await issue(sessions, amount=Decimal("50000"))
    repayment = await repay(sessions, amount=Decimal("30000"))
    operation_id = repayment.id if target == "возврат" else await issue_operation(fresh_engine, debt)
    before = await database(fresh_engine)

    with failing(model, write), pytest.raises(RuntimeError):
        await edit(sessions, operation_id, amount=Decimal("120000"))

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_delete_repayment_works_like_cancel(sessions, fresh_engine):
    """Защищает: удаление возврата — то же, что «Отменить»: операция снята, оба её долга — как до возврата (F19)."""
    await issue(sessions, amount=Decimal("100000"))
    await issue(sessions, amount=Decimal("50000"))
    before = await debts_state(fresh_engine)
    operation = await repay(sessions, amount=Decimal("120000"))

    await delete(sessions, operation.id)

    assert await debts_state(fresh_engine) == before
    assert await fetch(fresh_engine, f"SELECT is_active FROM transactions WHERE id = {operation.id}") == [(False,)]
    await assert_one_truth(fresh_engine)


REMOVE_DEBT = {  # удалить выдачу или долг целиком (DELETE /api/debts/{id}) — одно правило
    "выдача": lambda sessions, debt, operation_id: delete(sessions, operation_id),
    "долг": lambda sessions, debt, operation_id: delete_debt(sessions, debt.id),
}


@pytest.mark.anyio
@pytest.mark.parametrize("remove", REMOVE_DEBT.values(), ids=REMOVE_DEBT.keys())
async def test_delete_issue_or_debt_hides_both_when_nothing_repaid(sessions, fresh_engine, remove):
    """Защищает: удаление выдачи без возвратов и удаление долга скрывают и долг, и операцию выдачи
    (is_active = false); в итог он больше не входит (F19)."""
    debt = await issue(sessions)
    await issue(sessions, amount=Decimal("50000"))
    operation_id = await issue_operation(fresh_engine, debt)

    await remove(sessions, debt, operation_id)

    assert await fetch(fresh_engine, f"SELECT is_active FROM debts WHERE id = {debt.id}") == [(False,)]
    assert await fetch(fresh_engine, f"SELECT is_active FROM transactions WHERE id = {operation_id}") == [(False,)]
    async with sessions() as session:
        assert await service.debt_totals(session, user_id=USER) == {("they_owe", "UZS"): Decimal("50000.00")}
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("remove", REMOVE_DEBT.values(), ids=REMOVE_DEBT.keys())
async def test_delete_issue_or_debt_with_repayments_is_refused(sessions, fresh_engine, remove):
    """Защищает: долг, по которому что-то погашено — возвратом или связью legacy, — не удаляется ни через его
    выдачу, ни целиком: отказ, в базе ничего не меняется; после отмены возврата — удаляется (F19)."""
    repaid = await issue(sessions)
    repayment = await repay(sessions)
    old = await issue(sessions, person_name="Камола")
    await add_legacy(fresh_engine, old, Decimal("10000"))
    before = await database(fresh_engine)

    for debt in (repaid, old):
        with pytest.raises(service.DebtServiceError, match="погашено"):
            await remove(sessions, debt, await issue_operation(fresh_engine, debt))
    assert await database(fresh_engine) == before

    await cancel(sessions, repayment.id)
    await remove(sessions, repaid, await issue_operation(fresh_engine, repaid))
    assert await fetch(fresh_engine, f"SELECT is_active FROM debts WHERE id = {repaid.id}") == [(False,)]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_delete_old_debt_without_issue_link_follows_same_rule(sessions, fresh_engine):
    """Защищает: старый долг без связи issue удаляется по тому же правилу: ничего не погашено — скрыт; в строке
    paid_amount больше 0, пусть и без связей, — отказ, в базе ничего не меняется
    (вопрос 40, подтверждено владельцем 17.12)."""
    async with sessions() as session:  # строки, как их оставил бот v0.9.0, до переноса
        empty = Debt(user_id=USER, direction="they_owe", person_name="Сардор", amount=Decimal("70000"),
                     paid_amount=0, currency="UZS", status="active")
        paid = Debt(user_id=USER, direction="they_owe", person_name="Сардор", amount=Decimal("70000"),
                    paid_amount=Decimal("20000"), currency="UZS", status="partial")
        session.add_all([empty, paid])
        await session.commit()

    await delete_debt(sessions, empty.id)
    before = await database(fresh_engine)
    with pytest.raises(service.DebtServiceError, match="20000.00 UZS"):
        await delete_debt(sessions, paid.id)

    assert await database(fresh_engine) == before
    assert await fetch(fresh_engine, "SELECT id, is_active FROM debts ORDER BY id") == [(empty.id, False), (paid.id, True)]


@pytest.mark.anyio
@pytest.mark.parametrize("act", [close_debt, delete_debt], ids=["закрыть", "удалить"])
@pytest.mark.parametrize("old_way", [False, True], ids=["скрыт сервисом", "скрыт старым маршрутом"])
async def test_hidden_debt_is_not_found_for_close_or_delete(sessions, fresh_engine, act, old_way):
    """Защищает: скрытый (удалённый) долг по номеру не закрывают и не удаляют повторно — отказ «не найден», как
    у старого маршрута; в базе ничего не меняется: ни операции и связи на скрытый долг, ни скрытой выдачи (F19)."""
    debt = await issue(sessions)
    if old_way:  # так скрывает DELETE /api/debts/{id} в v0.9.0: без проверок, выдача остаётся
        async with fresh_engine.begin() as conn:
            await conn.execute(text(f"UPDATE debts SET is_active = false WHERE id = {debt.id}"))
    else:
        await delete_debt(sessions, debt.id)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match="Долг не найден"):
        await act(sessions, debt.id)

    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_delete_person_hides_only_empty_records(sessions, fresh_engine):
    """Защищает: удаление человека — проверка delete_person из api/routers/debts.py как есть: записи человека
    без долга и без операций долга скрываются, обычная операция с его именем не мешает; есть долг больше 0
    или операция долга с его именем — отказ, в базе ничего не меняется; человек с тем же именем у другого
    пользователя не тронут (F19)."""
    nodira = await add_person(sessions, "Нодира")
    someone_elses = await add_person(sessions, "Нодира", user_id=USER + 1)
    await add_person(sessions, "Сардор")
    await issue(sessions)
    await add_person(sessions, "Камола")
    async with sessions() as session:
        session.add_all([  # долг из Mini App v0.9.0 — только операция с именем (вид 5); у Нодиры — не долг
            Transaction(user_id=USER, type="expense", amount=Decimal("1000"), currency="UZS",
                        category="Долг выдан", source="debt_given", person_name="Камола"),
            Transaction(user_id=USER, type="expense", amount=Decimal("5000"), currency="UZS",
                        category="Подарки", person_name="Нодира")])
        await session.commit()

    assert await delete_person(sessions, "Нодира") == 1
    assert await fetch(fresh_engine, "SELECT id, is_active FROM debts WHERE person_name = 'Нодира' ORDER BY id") == [
        (nodira.id, False), (someone_elses.id, True)]
    before = await database(fresh_engine)
    for person_name in ("Сардор", "Камола"):
        with pytest.raises(service.DebtServiceError):
            await delete_person(sessions, person_name)
    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("model", [Transaction, Debt], ids=["операция", "долг"])
async def test_failure_during_debt_delete_rolls_back_everything(sessions, fresh_engine, model):
    """Защищает: сбой посреди удаления долга — при скрытии выдачи или долга — откатывает всё действие."""
    debt = await issue(sessions)
    before = await database(fresh_engine)

    with failing(model, "before_update"), pytest.raises(RuntimeError):
        await delete_debt(sessions, debt.id)

    assert await database(fresh_engine) == before


async def not_migrated(sessions, engine) -> dict:
    """Долги, где paid_amount в строке не равен сумме связей: старый долг Сардора до переноса (этап 1б) — погашено
    60 000, связей нет; и долг Камолы, по которому старый канал v0.9.0 записал ещё 60 000 мимо связей."""
    async with sessions() as session:
        old = Debt(user_id=USER, direction="they_owe", person_name="Сардор", amount=Decimal("100000"),
                   paid_amount=Decimal("60000"), currency="UZS", status="partial")
        session.add(old)
        await session.commit()
    debt = await issue(sessions, person_name="Камола")
    repayment = await repay(sessions, person_name="Камола")
    async with engine.begin() as conn:
        await conn.execute(text(f"UPDATE debts SET paid_amount = paid_amount + 60000 WHERE id = {debt.id}"))
    return {"old": old.id, "issue": await issue_operation(engine, debt), "repayment": repayment.id}


NOT_MIGRATED = {
    "возврат части": lambda sessions, records: repay(sessions, amount=Decimal("10000")),
    "закрыть долг": lambda sessions, records: close_debt(sessions, records["old"]),
    "закрыть всё у человека": lambda sessions, records: close_person(sessions),
    "отменить возврат": lambda sessions, records: cancel(sessions, records["repayment"]),
    "удалить возврат": lambda sessions, records: delete(sessions, records["repayment"]),
    "править сумму возврата": lambda sessions, records: edit(sessions, records["repayment"], amount=Decimal("40000")),
    "править сумму выдачи": lambda sessions, records: edit(sessions, records["issue"], amount=Decimal("95000")),
}


OLD_DEBT_REFUSAL = "Этот долг пока нельзя изменить: по нему есть записи старой версии"


@pytest.mark.anyio
@pytest.mark.parametrize("action", NOT_MIGRATED.values(), ids=NOT_MIGRATED.keys())
async def test_debt_whose_paid_amount_differs_from_links_is_refused(sessions, fresh_engine, action, caplog):
    """Защищает: сервис не меняет долг, где paid_amount в строке не равен сумме связей, — старый долг до переноса
    или погашенный старым каналом мимо связей: остаток по связям завысил бы долг, а пересчёт стёр бы погашенное.
    Текст отказа — для человека, без «перенос» и «этап 1б»: он доходит до бота и Mini App как есть; номер долга
    и суммы — в журнал, без имени (пункт приёмки 19.12). В базе ничего не меняется (по независимой проверке)."""
    records = await not_migrated(sessions, fresh_engine)
    before = await database(fresh_engine)
    caplog.set_level(logging.WARNING, logger=service.__name__)

    with pytest.raises(service.DebtServiceError) as refused:
        await action(sessions, records)

    assert str(refused.value) == OLD_DEBT_REFUSAL
    [record] = [record for record in caplog.records if record.name == service.__name__]
    assert record.levelno == logging.WARNING
    assert re.match(r"Долг \d+ не изменён: погашено \d+\.\d\d, по связям \d", record.getMessage())
    assert "Сардор" not in caplog.text and "Камола" not in caplog.text
    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_cancel_waits_for_repayment_in_progress(sessions, fresh_engine):
    """Защищает: «Отменить» ждёт возврат, который держит тот же долг (SELECT … FOR UPDATE), и пересчитывает долг
    после него: погашенным остаётся новый возврат, а не ноль (по независимой проверке)."""
    debt = await issue(sessions)
    operation = await repay(sessions)

    cancelling = await while_held(fresh_engine, lambda held: repay(held, amount=Decimal("20000")),
                                  lambda: cancel(sessions, operation.id))
    await cancelling

    assert await debts_state(fresh_engine) == [(debt.id, Decimal("20000.00"), "partial")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_edit_repayment_waits_for_repayment_in_progress(sessions, fresh_engine):
    """Защищает: правка суммы возврата ждёт возврат, который держит долги человека, и раскладывает новую сумму
    по остатку после него: старому долгу — не больше его остатка (по независимой проверке)."""
    older = await issue(sessions, amount=Decimal("100000"))
    newer = await issue(sessions, amount=Decimal("50000"))
    operation = await repay(sessions)

    editing = await while_held(fresh_engine, lambda held: repay(held, amount=Decimal("20000")),
                               lambda: edit(sessions, operation.id, amount=Decimal("120000")))
    await editing

    assert await links_of(fresh_engine, operation) == [(older.id, "repayment", Decimal("80000.00")),
                                                       (newer.id, "repayment", Decimal("40000.00"))]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_edit_issue_waits_for_repayment_in_progress(sessions, fresh_engine):
    """Защищает: правка суммы выдачи ждёт возврат, который держит долг, и сверяет новую сумму с погашенным после
    него: сумма долга не становится меньше погашенного (по независимой проверке)."""
    debt = await issue(sessions)
    await repay(sessions)
    operation_id = await issue_operation(fresh_engine, debt)

    editing = await while_held(fresh_engine, lambda held: repay(held, amount=Decimal("40000")),
                               lambda: edit(sessions, operation_id, amount=Decimal("50000")))
    with pytest.raises(service.DebtServiceError, match="70000.00 UZS"):
        await editing

    assert await fetch(fresh_engine, "SELECT amount, paid_amount, status FROM debts") == [
        (Decimal("100000.00"), Decimal("70000.00"), "partial")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("remove", REMOVE_DEBT.values(), ids=REMOVE_DEBT.keys())
async def test_delete_issue_or_debt_waits_for_repayment_in_progress(sessions, fresh_engine, remove):
    """Защищает: удаление выдачи или долга ждёт возврат, который держит долг, и после него видит погашенное:
    долг с возвратом не скрывается (по независимой проверке)."""
    debt = await issue(sessions)
    operation_id = await issue_operation(fresh_engine, debt)

    removing = await while_held(fresh_engine, lambda held: repay(held, amount=Decimal("20000")),
                                lambda: remove(sessions, debt, operation_id))
    with pytest.raises(service.DebtServiceError, match="20000.00 UZS"):
        await removing

    assert await fetch(fresh_engine, f"SELECT is_active, paid_amount FROM debts WHERE id = {debt.id}") == [
        (True, Decimal("20000.00"))]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_delete_person_waits_for_delete_of_his_debt_in_progress(sessions, fresh_engine):
    """Защищает: удаление человека ждёт удаление его последнего долга и решает по тому, что осталось: долг уже
    скрыт, значит, скрывается и пустая запись человека (по независимой проверке)."""
    person = await add_person(sessions, "Сардор")
    debt = await issue(sessions)

    deleting = await while_held(fresh_engine, lambda held: delete_debt(held, debt.id),
                                lambda: delete_person(sessions, "Сардор"))

    assert await deleting == 1
    assert await fetch(fresh_engine, "SELECT id, is_active FROM debts ORDER BY id") == [(person.id, False),
                                                                                       (debt.id, False)]


@pytest.mark.anyio
@pytest.mark.parametrize("second", [cancel, lambda sessions, operation_id: edit(sessions, operation_id,
                                                                                 amount=Decimal("10000"))],
                         ids=["отменить", "править"])
async def test_action_on_operation_waits_for_its_cancel_in_progress(sessions, fresh_engine, second):
    """Защищает: действие над операцией сначала блокирует её саму: «Отменить» и правка ждут отмену той же
    операции и после неё отказывают — операция уже снята (по независимой проверке)."""
    await issue(sessions)
    operation = await repay(sessions)

    waiting = await while_held(fresh_engine, lambda held: cancel(held, operation.id),
                               lambda: second(sessions, operation.id))
    with pytest.raises(service.DebtServiceError, match="уже снята"):
        await waiting

    await assert_one_truth(fresh_engine)


async def in_queue(engine, count: int) -> None:
    """Ждёт, пока count действий не встанут в очередь за блокировкой (pg_stat_activity: wait_event_type = 'Lock')."""
    for _ in range(200):
        [(waiting,)] = await fetch(engine, "SELECT count(*) FROM pg_stat_activity "
                                           "WHERE datname = current_database() AND wait_event_type = 'Lock'")
        if waiting == count:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"в очереди за блокировкой не {count} действий")


async def queued(engine, lock_sql: str, first, second) -> list:
    """Отдельное соединение держит то, что верный порядок блокирует первым (lock_sql); первое действие встаёт за
    ним в очередь, следом второе, затем блокировка отпускается. Возвращает результаты обоих действий или их ошибки."""
    tasks = []
    try:
        async with engine.connect() as holder:  # выход из with — rollback: блокировка отпущена
            await holder.execute(text(lock_sql))
            for action in (first, second):
                tasks.append(asyncio.create_task(action()))
                await in_queue(engine, len(tasks))
    finally:
        results = await asyncio.gather(*tasks, return_exceptions=True)
    return results


def no_deadlock(results) -> None:
    """Оба действия завершились или одно — понятным отказом сервиса. Взаимная блокировка (ошибка PostgreSQL 40P01,
    deadlock detected) и любая другая ошибка роняют тест."""
    errors = [result for result in results if isinstance(result, BaseException)]
    assert len(errors) < len(results) and all(isinstance(error, service.DebtServiceError) for error in errors), \
        f"действия упали: {errors!r}"


async def statuses(engine, *debts) -> list:
    return await fetch(engine, f"SELECT status FROM debts WHERE id IN ({', '.join(str(d.id) for d in debts)}) ORDER BY id")


async def close_and_edit(sessions, engine, person_name: str = "Сардор") -> tuple:
    """Возврат на два долга закрыл первый, третий долг открыт: «Закрыть» по человеку блокирует открытые — второй
    и третий, правка возврата — все долги человека; общих открытых — два."""
    first = await issue(sessions, person_name=person_name, amount=Decimal("100000"))
    second = await issue(sessions, person_name=person_name, amount=Decimal("50000"))
    third = await issue(sessions, person_name=person_name, amount=Decimal("80000"))
    operation = await repay(sessions, person_name=person_name, amount=Decimal("120000"))
    assert await statuses(engine, first, second, third) == [("closed",), ("partial",), ("active",)]
    return (f"SELECT 1 FROM debts WHERE id = {second.id} FOR UPDATE",
            lambda: close_person(sessions, person_name=person_name),
            lambda: edit(sessions, operation.id, amount=Decimal("130000")))


async def cancel_and_repay(sessions, engine, person_name: str = "Сардор") -> tuple:
    """Возврат на два долга закрыл первый, правка выдачи снова его открыла: «Отменить» возврата блокирует долги
    своих связей, новый возврат — открытые долги человека; общих открытых — два."""
    first = await issue(sessions, person_name=person_name, amount=Decimal("100000"))
    second = await issue(sessions, person_name=person_name, amount=Decimal("50000"))
    operation = await repay(sessions, person_name=person_name, amount=Decimal("120000"))
    await edit(sessions, await issue_operation(engine, first), amount=Decimal("150000"))
    assert await statuses(engine, first, second) == [("partial",), ("partial",)]
    return (f"SELECT 1 FROM debts WHERE id = {first.id} FOR UPDATE",
            lambda: cancel(sessions, operation.id),
            lambda: repay(sessions, person_name=person_name, amount=Decimal("10000")))


async def cancel_and_edit(sessions, engine, person_name: str = "Сардор") -> tuple:
    """«Отменить» и правка одного возврата на два долга: обе сначала блокируют общую операцию, потом её долги."""
    await issue(sessions, person_name=person_name, amount=Decimal("100000"))
    await issue(sessions, person_name=person_name, amount=Decimal("50000"))
    operation = await repay(sessions, person_name=person_name, amount=Decimal("120000"))
    return (f"SELECT 1 FROM transactions WHERE id = {operation.id} FOR UPDATE",
            lambda: cancel(sessions, operation.id),
            lambda: edit(sessions, operation.id, amount=Decimal("130000")))


LOCK_PAIRS = {
    "закрыть всё у человека и править возврат": close_and_edit,
    "отменить возврат и новый возврат": cancel_and_repay,
    "отменить и править один возврат": cancel_and_edit,
}


@pytest.mark.anyio
@pytest.mark.parametrize("swap", [False, True], ids=["прямо", "наоборот"])
@pytest.mark.parametrize("pair", LOCK_PAIRS.values(), ids=LOCK_PAIRS.keys())
async def test_simultaneous_actions_do_not_wait_for_each_other_in_a_circle(sessions, fresh_engine, pair, swap):
    """Защищает: все действия блокируют записи в одном порядке — сначала операцию, потом долги по дате записи
    и номеру, — поэтому два действия над общими записями не ждут друг друга по кругу (взаимная блокировка, ошибка
    PostgreSQL 40P01): оба завершаются или одно — понятным отказом. Сначала действия встают в очередь за первой
    общей блокировкой, в обоих порядках, затем несколько раз запускаются вместе (вопрос 42)."""
    lock_sql, *actions = await pair(sessions, fresh_engine)
    if swap:
        actions.reverse()

    no_deadlock(await queued(fresh_engine, lock_sql, *actions))
    for attempt in range(5):  # без остановки: оба действия запускаются вместе
        _, *actions = await pair(sessions, fresh_engine, person_name=f"Сардор {attempt}")
        no_deadlock(await asyncio.gather(*(action() for action in actions), return_exceptions=True))

    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_issue_and_repayment_write_given_operation_date(sessions, fresh_engine):
    """Защищает: выдача и возврат с датой операции пишут её в transactions.date — запись задним числом, как date
    в POST /api/debts/add_tx; без даты — текущее время Ташкента, как раньше."""
    debt = await issue(sessions, date=datetime(2026, 12, 1, 9, 30))
    repayment = await repay(sessions, date=datetime(2026, 12, 5, 18, 0))
    start = now_tashkent()
    plain = await repay(sessions)
    end = now_tashkent()

    dates = dict(await fetch(fresh_engine, "SELECT id, date FROM transactions"))
    assert dates[await issue_operation(fresh_engine, debt)] == datetime(2026, 12, 1, 9, 30)
    assert dates[repayment.id] == datetime(2026, 12, 5, 18, 0)
    assert start <= dates[plain.id] <= end
    await assert_one_truth(fresh_engine)


async def refusal_records(sessions, engine) -> dict:
    """Записи для каждого отказа сервиса: долг Сардора с возвратом, снятый возврат, операция без связи, старый долг
    Ольги до переноса и возврат Азиза, связанный и с долгом Бекзода."""
    debt = await issue(sessions)
    repayment = await repay(sessions)
    cancelled = await repay(sessions, amount=Decimal("10000"))
    await cancel(sessions, cancelled.id)
    unlinked = await add_expense(sessions)
    async with sessions() as session:  # погашено 60 000, связей нет — как до переноса (этап 1б)
        session.add(Debt(user_id=USER, direction="they_owe", person_name="Ольга", amount=Decimal("100000"),
                         paid_amount=Decimal("60000"), currency="UZS", status="partial"))
        await session.commit()
    await issue(sessions, person_name="Азиз")
    other = await issue(sessions, person_name="Бекзод")
    mixed = await repay(sessions, person_name="Азиз")
    async with engine.begin() as conn:  # связь возврата Азиза с долгом Бекзода — вручную, мимо сервиса
        await conn.execute(text(f"INSERT INTO debt_links (debt_id, transaction_id, role, amount, created_at) "
                                f"VALUES ({other.id}, {mixed.id}, 'repayment', 5000, now())"))
    return {"debt": debt.id, "issue": await issue_operation(engine, debt), "repayment": repayment.id,
            "cancelled": cancelled.id, "unlinked": unlinked.id, "mixed": mixed.id}


REFUSALS = {  # отказ → класс, начало текста и действие; классы — по имени: их нет в сервисе до шага
    "долг не найден — закрыть": ("NotFoundError", "Долг не найден", lambda s, r: close_debt(s, 10 ** 6)),
    "долг не найден — удалить": ("NotFoundError", "Долг не найден", lambda s, r: delete_debt(s, 10 ** 6)),
    "операция не найдена": ("NotFoundError", "Операция не найдена", lambda s, r: cancel(s, 10 ** 6)),
    "операция уже снята": ("NotFoundError", "Операция уже снята",
                           lambda s, r: edit(s, r["cancelled"], description="наличными")),
    "операция не связана с долгом": ("NotLinkedError", "Операция не связана с долгом",
                                     lambda s, r: delete(s, r["unlinked"])),
    "сумма float": ("DebtServiceError", "Сумма — число Decimal", lambda s, r: issue(s, amount=1.5)),
    "сумма не число": ("DebtServiceError", "Сумма — число$", lambda s, r: issue(s, amount="сто")),
    "сумма 0": ("DebtServiceError", "Сумма — больше 0", lambda s, r: issue(s, amount=Decimal("0"))),
    "валюта выдачи не из списка": ("DebtServiceError", "Валюта — одна из", lambda s, r: issue(s, currency="EUR")),
    "валюта без открытого долга в ней": ("DebtServiceError", "Валюта — одна из",
                                         lambda s, r: repay(s, currency="EUR")),
    "код валюты длиннее трёх знаков — возврат": ("DebtServiceError", "Валюта — одна из",
                                                 lambda s, r: repay(s, currency="EURO")),
    "код валюты длиннее трёх знаков — закрыть": ("DebtServiceError", "Валюта — одна из",
                                                 lambda s, r: close_person(s, currency="EURO")),
    "код валюты с непечатным знаком — возврат": ("DebtServiceError", "Валюта — одна из",
                                                 lambda s, r: repay(s, currency="EU\x00")),
    "код валюты с непечатным знаком — закрыть": ("DebtServiceError", "Валюта — одна из",
                                                 lambda s, r: close_person(s, currency="EU\n")),
    "направление": ("DebtServiceError", "Направление", lambda s, r: issue(s, direction="they_owes")),
    "имя": ("DebtServiceError", "Имя человека", lambda s, r: issue(s, person_name="")),
    "долг до переноса": ("DebtServiceError", "Этот долг пока нельзя изменить",
                         lambda s, r: repay(s, person_name="Ольга", amount=Decimal("10000"))),
    "возврат больше остатка": ("DebtServiceError", "Возврат больше остатка",
                               lambda s, r: repay(s, amount=Decimal("1000000"))),
    "возвращать нечего — мне должны": ("DebtServiceError", "Возвращать нечего: вам не должны в USD$",
                                       lambda s, r: repay(s, currency="USD")),
    "возвращать нечего — я должен": ("DebtServiceError", "Возвращать нечего: вы не должны в UZS$",
                                     lambda s, r: repay(s, direction="i_owe")),
    "закрывать нечего": ("DebtServiceError", "Закрывать нечего", lambda s, r: close_person(s, currency="USD")),
    "отменить выдачу": ("DebtServiceError", "Отменить можно только возврат", lambda s, r: cancel(s, r["issue"])),
    "поле не правится": ("DebtServiceError", "Эти поля операции не правятся",
                         lambda s, r: edit(s, r["repayment"], person_name="Камола")),
    "тип или валюта": ("DebtServiceError", "Тип и валюту", lambda s, r: edit(s, r["repayment"], currency="USD")),
    "выдача меньше погашенного": ("DebtServiceError", "Сумма выдачи меньше погашенного",
                                  lambda s, r: edit(s, r["issue"], amount=Decimal("1000"))),
    "связи к долгам разных людей": ("DebtServiceError", "Связи операции ведут к долгам разных людей",
                                    lambda s, r: edit(s, r["mixed"], amount=Decimal("15000"))),
    "по долгу погашено": ("DebtServiceError", "По долгу уже погашено", lambda s, r: delete_debt(s, r["debt"])),
    "человека не удалить": ("DebtServiceError", "Человека не удалить", lambda s, r: delete_person(s, "Сардор")),
}


@pytest.mark.anyio
@pytest.mark.parametrize("kind, text, act", REFUSALS.values(), ids=REFUSALS.keys())
async def test_refusal_type_tells_not_found_and_not_linked_apart(sessions, fresh_engine, kind, text, act):
    """Защищает различимые отказы для маршрутов этапа 2 — по типу, а не по тексту: долг или операция не найдены,
    операция уже снята — NotFoundError (в API — 404); операция не связана с долгом — NotLinkedError (её правит
    маршрут без сервиса); каждый другой отказ — сам DebtServiceError. Тексты прежние, в базе ничего не меняется."""
    records = await refusal_records(sessions, fresh_engine)
    before = await database(fresh_engine)

    with pytest.raises(service.DebtServiceError, match=f"^{text}") as refused:
        await act(sessions, records)

    assert type(refused.value) is getattr(service, kind)
    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("key", [key for key in REFUSALS if key.startswith("код валюты")])
async def test_bad_currency_code_is_refused_before_the_database(sessions, fresh_engine, key):
    """Защищает пункт приёмки 19.12: код валюты длиннее трёх знаков (debts.currency — String(3)) или с непечатным
    знаком возврат и «Закрыть» отклоняют до первого запроса к базе тем же текстом о валюте, а не ошибкой базы."""
    _, text, act = REFUSALS[key]

    with statements(fresh_engine) as sent, pytest.raises(service.DebtServiceError, match=f"^{text}"):
        await act(sessions, {})

    assert sent == []


@pytest.mark.anyio
async def test_people_list_every_person_with_open_remainders_and_nearest_due(sessions, fresh_engine):
    """Защищает чтение для списка и карточки: каждый человек пользователя — из не скрытых строк debts или
    действующих операций долга с его именем, как list_persons; остатки — как debt_totals(person_name=…), ближайший
    срок — по открытым долгам пары «направление, валюта»; долги — не скрытые, открытые и закрытые, без записи
    вида 4. Человек без долга — с пустыми остатками; скрытый долг, снятая операция, обычная операция с именем
    и чужой пользователь не видны; в каждом запросе — условие по user_id у debts и transactions."""
    first = await issue(sessions, due_date=datetime(2026, 12, 30))
    second = await issue(sessions, amount=Decimal("50000"), due_date=datetime(2026, 12, 20))
    await repay(sessions)
    owe = await issue(sessions, direction="i_owe", amount=Decimal("20000"))
    old = await add_old_debt(sessions, "EUR", Decimal("500"))
    await delete_debt(sessions, (await issue(sessions, amount=Decimal("7000"), due_date=datetime(2026, 12, 1))).id)
    olga = await issue(sessions, person_name="Ольга", amount=Decimal("200"), currency="USD",
                       due_date=datetime(2027, 1, 10))
    await close_person(sessions, person_name="Ольга", currency="USD")
    await add_person(sessions, "Нодира")
    await delete_debt(sessions, (await issue(sessions, person_name="Камола")).id)
    await issue(sessions, user_id=USER + 1)
    await issue(sessions, user_id=USER + 1, person_name="Лола")
    async with sessions() as session:
        session.add_all([  # возврат из Mini App v0.9.0 без выдачи; снятая выдача; обычный расход с именем
            Transaction(user_id=USER, type="income", amount=Decimal("25000"), currency="UZS",
                        category="Долг возвращён", source="debt_returned", person_name="Шахло"),
            Transaction(user_id=USER, type="expense", amount=Decimal("1000"), currency="UZS", category="Долг выдан",
                        source="debt_given", person_name="Улугбек", is_active=False),
            Transaction(user_id=USER, type="expense", amount=Decimal("5000"), currency="UZS", category="Подарки",
                        person_name="Бахром")])
        await session.commit()

    async with sessions() as session:
        with statements(fresh_engine) as sent:
            people = {person.name: person for person in await service.list_people(session, user_id=USER)}
        assert list(people) == ["Нодира", "Ольга", "Сардор", "Шахло"]
        for name, person in people.items():
            assert person.totals == await service.debt_totals(session, user_id=USER, person_name=name), name
    assert sent and not any(unfiltered(statement) for statement in sent), [unfiltered(s) for s in sent]
    sardor = people["Сардор"]
    assert sardor.totals == {("they_owe", "UZS"): Decimal("120000.00"), ("i_owe", "UZS"): Decimal("20000.00"),
                             ("they_owe", "EUR"): Decimal("500.00")}
    assert sardor.nearest_due == {("they_owe", "UZS"): datetime(2026, 12, 20), ("i_owe", "UZS"): None,
                                  ("they_owe", "EUR"): None}
    assert [debt.id for debt in sardor.debts] == [first.id, second.id, owe.id, old.id]
    assert [debt.id for debt in people["Ольга"].debts] == [olga.id]
    for name in ("Ольга", "Нодира", "Шахло"):
        assert (people[name].totals, people[name].nearest_due) == ({}, {}), name
    assert people["Нодира"].debts == people["Шахло"].debts == ()


@pytest.mark.anyio
async def test_person_history_shows_linked_and_named_operations_once_newest_first(sessions, fresh_engine):
    """Защищает историю в карточке: действующие операции, связанные с долгами человека, и операции долга с его
    именем без связи (долг из Mini App v0.9.0) — каждая один раз, сначала новые; снятый возврат, обычный расход
    с его именем, другой человек и тот же человек у другого пользователя не видны; в запросе и подзапросе — условие
    по user_id."""
    debt = await issue(sessions, date=datetime(2026, 12, 1))
    repayment = await repay(sessions, date=datetime(2026, 12, 5))
    cancelled = await repay(sessions, amount=Decimal("10000"), date=datetime(2026, 12, 6))
    await cancel(sessions, cancelled.id)
    await issue(sessions, person_name="Камола", date=datetime(2026, 12, 2))
    await issue(sessions, user_id=USER + 1, date=datetime(2026, 12, 3))
    async with sessions() as session:
        mini_app = Transaction(user_id=USER, type="expense", amount=Decimal("5000"), currency="UZS",
                               category="Долг выдан", source="debt_given", person_name="Сардор",
                               date=datetime(2026, 12, 4))
        session.add_all([mini_app, Transaction(user_id=USER, type="expense", amount=Decimal("700"), currency="UZS",
                                              category="Подарки", person_name="Сардор", date=datetime(2026, 12, 7))])
        await session.commit()

    async with sessions() as session:
        with statements(fresh_engine) as sent:
            history = await service.person_history(session, user_id=USER, person_name="Сардор")

    assert [operation.id for operation in history] == [repayment.id, mini_app.id,
                                                      await issue_operation(fresh_engine, debt)]
    assert sent and not any(unfiltered(statement) for statement in sent), [unfiltered(s) for s in sent]
