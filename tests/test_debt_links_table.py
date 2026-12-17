"""Таблица связей debt_links (F1): её создаёт старт python main.py, старые строки не меняются."""
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

import db.base
import main as app_start
from api import main as api_main
from conftest import PILOT_TABLES, own_db_url
from db.models import Debt, Transaction


async def run_start(monkeypatch, url) -> None:
    """Путь настоящего python main.py: _init_db, затем lifespan API — оба на тестовой базе."""
    engine = create_async_engine(own_db_url(url.database), poolclass=NullPool)
    monkeypatch.setattr(db.base, "engine", engine)  # его берёт _init_db
    monkeypatch.setattr(api_main, "engine", engine)  # его берёт lifespan
    await app_start._init_db()
    async with api_main.lifespan(api_main.app):
        pass


async def old_rows(engine) -> dict[str, list]:
    """Все строки всех таблиц, кроме таблиц пилота, по порядку первой колонки."""
    async with engine.connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names())
        return {table: (await conn.execute(text(f'SELECT * FROM "{table}" ORDER BY 1'))).all()
                for table in sorted(tables) if table not in PILOT_TABLES}


CHECKS = {"debt_links_amount_positive", "debt_links_role_known", "debt_links_legacy_without_operation"}
ONE_PER_DEBT = {"debt_links_one_issue_per_debt": "issue", "debt_links_one_legacy_per_debt": "legacy"}


async def assert_debt_links_schema(engine) -> None:
    """Колонки, индексы, уникальная пара, внешние ключи и ограничения debt_links — по каталогу PostgreSQL."""
    def read(sync_conn):
        insp = inspect(sync_conn)
        return (insp.get_columns("debt_links"), insp.get_indexes("debt_links"),
                insp.get_unique_constraints("debt_links"), insp.get_foreign_keys("debt_links"),
                insp.get_check_constraints("debt_links"))

    async with engine.connect() as conn:
        columns, indexes, uniques, foreign_keys, checks = await conn.run_sync(read)
    assert {c["name"]: c["nullable"] for c in columns} == {
        "id": False, "debt_id": False, "transaction_id": True,  # без операции — только legacy
        "role": False, "amount": False, "created_at": False,
    }
    assert {tuple(i["column_names"]) for i in indexes} >= {("debt_id",), ("transaction_id",)}
    assert [u["column_names"] for u in uniques] == [["debt_id", "transaction_id"]]
    assert {(tuple(fk["constrained_columns"]), fk["referred_table"], tuple(fk["referred_columns"]))
            for fk in foreign_keys} == {(("debt_id",), "debts", ("id",)),
                                        (("transaction_id",), "transactions", ("id",))}
    assert {check["name"] for check in checks} == CHECKS
    assert {i["name"]: (i["column_names"], i["dialect_options"].get("postgresql_where"))
            for i in indexes if i["unique"] and "duplicates_constraint" not in i} == {  # без индекса пары
        name: (["debt_id"], f"((role)::text = '{role}'::text)") for name, role in ONE_PER_DEBT.items()}


@pytest.mark.anyio
async def test_start_on_v090_database_creates_debt_links_and_keeps_rows(monkeypatch, v090_db_url, v090_engine):
    """Защищает: старт новой версии на базе v0.9.0 создаёт debt_links с индексами и внешними ключами,
    не падает на уже созданной таблице и не меняет ни одной строки старых таблиц."""
    before = await old_rows(v090_engine)
    assert before["debts"] and before["transactions"] and before["users"]

    await run_start(monkeypatch, v090_db_url)

    await assert_debt_links_schema(v090_engine)
    assert await old_rows(v090_engine) == before


@pytest.mark.anyio
async def test_fresh_database_has_debt_links(fresh_engine):
    """Защищает: на новой базе таблица связей та же — с индексами, уникальной парой и внешними ключами."""
    await assert_debt_links_schema(fresh_engine)


INSERT_LINK = text("INSERT INTO debt_links (debt_id, transaction_id, role, amount, created_at) "
                   "VALUES (:debt, :operation, :role, :amount, now())")


@pytest.mark.anyio
async def test_database_refuses_invalid_link(fresh_engine):
    """Защищает: база сама отказывает в неверной связи, кто бы её ни писал — сервис, скрипт переноса или запрос
    вручную: сумма не больше 0; роль не из issue, repayment, legacy; legacy с операцией или другая роль без неё;
    вторая issue или вторая legacy у одного долга. Верные строки рядом принимаются (вопрос 42)."""
    async with AsyncSession(fresh_engine, expire_on_commit=False) as session:  # вымышленные долги и операции
        debt, other = (Debt(user_id=700000001, direction="they_owe", person_name="Сардор", amount=Decimal("100000"),
                            paid_amount=0, currency="UZS", status="active") for _ in range(2))
        issue, repayment, extra = (Transaction(user_id=700000001, type="expense", amount=Decimal("100000"),
                                               currency="UZS", category="Долг выдан") for _ in range(3))
        session.add_all([debt, other, issue, repayment, extra])
        await session.commit()
    good = [(debt.id, issue.id, "issue", Decimal("100000")), (debt.id, None, "legacy", Decimal("10000")),
            (debt.id, repayment.id, "repayment", Decimal("5000"))]
    bad = [((other.id, repayment.id, "repayment", Decimal("0")), "debt_links_amount_positive"),
           ((other.id, repayment.id, "repayment", Decimal("-1")), "debt_links_amount_positive"),
           ((other.id, repayment.id, "gift", Decimal("10")), "debt_links_role_known"),
           ((other.id, repayment.id, "legacy", Decimal("10")), "debt_links_legacy_without_operation"),
           ((other.id, None, "repayment", Decimal("10")), "debt_links_legacy_without_operation"),
           ((other.id, None, "issue", Decimal("10")), "debt_links_legacy_without_operation"),
           ((debt.id, extra.id, "issue", Decimal("10")), "debt_links_one_issue_per_debt"),
           ((debt.id, None, "legacy", Decimal("5")), "debt_links_one_legacy_per_debt")]

    for row in good:
        async with fresh_engine.begin() as conn:
            await conn.execute(INSERT_LINK, dict(zip(("debt", "operation", "role", "amount"), row)))
    for row, constraint in bad:
        with pytest.raises(IntegrityError, match=constraint):
            async with fresh_engine.begin() as conn:
                await conn.execute(INSERT_LINK, dict(zip(("debt", "operation", "role", "amount"), row)))

    async with fresh_engine.connect() as conn:
        rows = (await conn.execute(text("SELECT debt_id, transaction_id, role, amount FROM debt_links ORDER BY id"))).all()
    assert [tuple(row) for row in rows] == good
