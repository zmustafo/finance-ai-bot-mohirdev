"""Перенос старых записей (этап 1б, F2): db/migrate_old_debts.py на базе формы v0.9.0 со всеми девятью видами
(docs/ARCHITECTURE.md, раздел 3, «Старые записи»). Скрипт запускается только на тестовых базах finance_test_*."""
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from conftest import PILOT_TABLES, V090_T0, V090_USER_ID
from core.services import debts as service
from db import migrate_old_debts as migrate

A, B = V090_USER_ID, V090_USER_ID + 1
D, DAY = Decimal, timedelta(days=1)

# Связи после переноса базы v0.9.0: пользователь, имя и сумма долга ← операция (её person_name или описание)
# и её сумма, роль, сумма связи. Каждый вид — как в разделе 3.
EXPECTED_LINKS = {
    # вид 1 «📤 Расход»; вид 2 «📥 Приход» на 200 000; возврат на 50 000 удалён — остаток paid_amount связью legacy
    (A, "Сардор", D(500000), "Дал в долг: Сардор", D(500000), "issue", D(500000)),
    (A, "Сардор", D(500000), "Вернул долг: Сардор", D(200000), "repayment", D(200000)),
    (A, "Сардор", D(500000), None, None, "legacy", D(50000)),
    # вид 1 из ИИ-разбора
    (A, "Ольга", D(200), "Взял в долг: Ольга", D(200), "issue", D(200)),
    # вид 2 с переплатой: связь не больше paid_amount, 50 000 остаются без связи
    (A, "Тимур", D(100000), "Дал в долг: Тимур", D(100000), "issue", D(100000)),
    (A, "Тимур", D(100000), "Вернул долг: Тимур", D(150000), "repayment", D(100000)),
    # вид 3: доход «Вернул долг: …» без долга «мне должны» — выдача долга «я должен»
    (A, "Нодира", D(80000), "Вернул долг: Нодира", D(80000), "issue", D(80000)),
    # код валюты не из списка переносится как есть
    (A, "Жасур", D(100), "Дал в долг: Жасур", D(100), "issue", D(100)),
    # виды 6 и 7: маршруты API
    (A, "Дилшод", D(400000), "Дилшод", D(400000), "issue", D(400000)),
    (A, "Дилшод", D(400000), "Дилшод", D(150000), "repayment", D(150000)),
    # вид 5: документ на каждую выдачу; возврат 350 000 — на оба, сначала на старый
    (A, "Бекзод", D(300000), "Бекзод", D(300000), "issue", D(300000)),
    (A, "Бекзод", D(300000), "Бекзод", D(100000), "repayment", D(100000)),
    (A, "Бекзод", D(300000), "Бекзод", D(350000), "repayment", D(200000)),
    (A, "Бекзод", D(200000), "Бекзод", D(200000), "issue", D(200000)),
    (A, "Бекзод", D(200000), "Бекзод", D(350000), "repayment", D(150000)),
    # вид 5 «я должен» с переплатой 20
    (A, "Азиз", D(50), "Азиз", D(50), "issue", D(50)),
    (A, "Азиз", D(50), "Азиз", D(70), "repayment", D(50)),
    # второй пользователь с теми же именами — свои долги и свои связи
    (B, "Сардор", D(70000), "Дал в долг: Сардор", D(70000), "issue", D(70000)),
    (B, "Сардор", D(70000), "Вернул долг: Сардор", D(30000), "repayment", D(30000)),
    (B, "Бекзод", D(300000), "Бекзод", D(300000), "issue", D(300000)),
    # два открытых долга: бот гасил самый новый — 40 000 на долг 30 000, сверх него 10 000 без связи;
    # потом 20 000 — на старый
    (B, "Лола", D(50000), "Дал в долг: Лола", D(50000), "issue", D(50000)),
    (B, "Лола", D(30000), "Дал в долг: Лола", D(30000), "issue", D(30000)),
    (B, "Лола", D(30000), "Вернул долг: Лола", D(40000), "repayment", D(30000)),
    (B, "Лола", D(50000), "Вернул долг: Лола", D(20000), "repayment", D(20000)),
}
# Остатки открытых долгов после переноса — как их показывает сервис этапа 1а
EXPECTED_TOTALS = {
    A: {("they_owe", "UZS"): D(550000), ("they_owe", "EUR"): D(100), ("i_owe", "USD"): D(200),
        ("i_owe", "UZS"): D(80000)},
    B: {("they_owe", "UZS"): D(390000)},
}


async def table_names(engine) -> set[str]:
    async with engine.connect() as conn:
        return set(await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names()))


async def fetch(engine, sql: str) -> list:
    async with engine.connect() as conn:
        return (await conn.execute(text(sql))).all()


async def rows(engine, table: str) -> list:
    """Все строки таблицы по порядку первой колонки; таблицы нет — пусто."""
    if table not in await table_names(engine):
        return []
    return await fetch(engine, f'SELECT * FROM "{table}" ORDER BY 1')


async def database(engine) -> dict[str, list]:
    """Все строки всех таблиц базы."""
    return {table: await rows(engine, table) for table in sorted(await table_names(engine))}


async def links(engine) -> set[tuple]:
    """Связи в виде строк EXPECTED_LINKS."""
    return {tuple(row) for row in await fetch(engine, """
        SELECT d.user_id, d.person_name, d.amount, coalesce(t.person_name, t.description), t.amount,
               l.role, l.amount
          FROM debt_links l JOIN debts d ON d.id = l.debt_id
          LEFT JOIN transactions t ON t.id = l.transaction_id""")}


async def assert_migrated(engine) -> None:
    """Перенесённая база по правилам раздела 3. Мягче assert_one_truth из test_debt_service.py: там у каждого долга
    есть выдача и у каждой операции связи на всю сумму, а после переноса долг без найденной выдачи, переплата,
    несвязанная операция и удалённые записи остаются как есть. Здесь:
    - у каждого действующего долга сумма связей repayment действующих операций и legacy равна paid_amount;
    - выдача у долга одна и на всю сумму или её нет; статус долга с суммой — по связям;
    - у каждой операции сумма связей не больше её суммы;
    - связь — только между действующими записями одного пользователя."""
    debts = await fetch(engine, """
        SELECT d.id, d.amount, d.paid_amount, d.status,
               coalesce(sum(l.amount) FILTER (WHERE l.role = 'legacy' OR l.role = 'repayment' AND t.is_active), 0)
                   AS repaid,
               count(l.id) FILTER (WHERE l.role = 'issue') AS issues,
               coalesce(sum(l.amount) FILTER (WHERE l.role = 'issue'), 0) AS issued
          FROM debts d LEFT JOIN debt_links l ON l.debt_id = d.id LEFT JOIN transactions t ON t.id = l.transaction_id
         WHERE d.is_active GROUP BY d.id ORDER BY d.id""")
    for debt in debts:
        assert debt.repaid == debt.paid_amount, f"долг {debt.id}: связи {debt.repaid}, paid_amount {debt.paid_amount}"
        assert debt.issues <= 1 and debt.issued in (0, debt.amount), f"долг {debt.id}: выдача {debt.issued}"
        if debt.amount > 0:
            status = "active" if debt.repaid <= 0 else "closed" if debt.repaid >= debt.amount else "partial"
            assert debt.status == status, f"долг {debt.id}: статус {debt.status}, по связям {status}"
    assert await fetch(engine, """
        SELECT t.id FROM transactions t JOIN debt_links l ON l.transaction_id = t.id
         GROUP BY t.id, t.amount HAVING sum(l.amount) > t.amount""") == []
    assert await fetch(engine, """
        SELECT l.id FROM debt_links l JOIN debts d ON d.id = l.debt_id
          LEFT JOIN transactions t ON t.id = l.transaction_id
         WHERE NOT d.is_active OR t.user_id <> d.user_id OR NOT t.is_active""") == []


@pytest.mark.anyio
async def test_apply_links_every_kind_as_section_3_says(v090_db_url, v090_engine):
    """Защищает: каждый вид связан, как в разделе 3, — выдачи ролью issue, возвраты ролью repayment не больше
    paid_amount, недостающая часть paid_amount — одной связью legacy; вид 5 — документ на каждую выдачу, возврат
    на две выдачи связан с обеими; переплаты, дважды записанный долг, удалённые записи, человек без долга
    и возврат обычным доходом — без связей; записи разных пользователей с одним именем не смешиваются."""
    await migrate.run(v090_db_url, apply=True)

    assert await links(v090_engine) == EXPECTED_LINKS


@pytest.mark.anyio
async def test_apply_adds_only_documents_and_keeps_old_rows(v090_db_url, v090_engine):
    """Защищает: старые строки debts и transactions не меняются; новые строки debts — только документы вида 5:
    сумма, валюта, направление, имя, дата и описание — из операции выдачи, paid_amount и статус — по связям."""
    debts, operations = await rows(v090_engine, "debts"), await rows(v090_engine, "transactions")

    await migrate.run(v090_db_url, apply=True)

    debts_after = await rows(v090_engine, "debts")
    assert debts_after[:len(debts)] == debts
    assert await rows(v090_engine, "transactions") == operations
    assert {(d.user_id, d.direction, d.person_name, d.amount, d.currency, d.created_at, d.description,
             d.paid_amount, d.status, d.is_active) for d in debts_after[len(debts):]} == {
        (A, "they_owe", "Бекзод", D(300000), "UZS", V090_T0 + DAY, None, D(300000), "closed", True),
        (A, "they_owe", "Бекзод", D(200000), "UZS", V090_T0 + 2 * DAY, "на телефон", D(150000), "partial", True),
        (A, "i_owe", "Азиз", D(50), "USD", V090_T0 + DAY, None, D(50), "closed", True),
        (B, "they_owe", "Бекзод", D(300000), "UZS", V090_T0 + DAY, None, D(0), "active", True),
    }


@pytest.mark.anyio
async def test_migrated_database_passes_section_3_check(v090_db_url, v090_engine):
    """Защищает: перенесённая база верна по правилам раздела 3 (assert_migrated), а остатки открытых долгов — суммы
    amount − paid_amount старых долгов и документов вида 5 — сервис этапа 1а видит у каждого пользователя."""
    await migrate.run(v090_db_url, apply=True)

    await assert_migrated(v090_engine)
    async with AsyncSession(v090_engine) as session:
        for user_id, totals in EXPECTED_TOTALS.items():
            assert await service.debt_totals(session, user_id=user_id) == totals


@pytest.mark.anyio
async def test_dry_run_writes_nothing_and_creates_no_tables(v090_db_url, v090_engine):
    """Защищает: пробный прогон на базе v0.9.0, где ещё нет таблиц пилота, работает, ничего не пишет и таблиц не
    создаёт — владелец запускает его до новой версии."""
    before = await database(v090_engine)
    assert not set(before) & set(PILOT_TABLES)

    out = await migrate.run(v090_db_url)

    assert "Пробный прогон" in out
    assert await database(v090_engine) == before
