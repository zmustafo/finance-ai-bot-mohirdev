"""Таблица связей debt_links (F1): её создаёт старт python main.py, старые строки не меняются."""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import db.base
import main as app_start
from api import main as api_main
from conftest import own_db_url


async def run_start(monkeypatch, url) -> None:
    """Путь настоящего python main.py: _init_db, затем lifespan API — оба на тестовой базе."""
    engine = create_async_engine(own_db_url(url.database), poolclass=NullPool)
    monkeypatch.setattr(db.base, "engine", engine)  # его берёт _init_db
    monkeypatch.setattr(api_main, "engine", engine)  # его берёт lifespan
    await app_start._init_db()
    async with api_main.lifespan(api_main.app):
        pass


async def old_rows(engine) -> dict[str, list]:
    """Все строки всех таблиц, кроме debt_links, по порядку первой колонки."""
    async with engine.connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names())
        return {table: (await conn.execute(text(f'SELECT * FROM "{table}" ORDER BY 1'))).all()
                for table in sorted(tables) if table != "debt_links"}


async def assert_debt_links_schema(engine) -> None:
    """Колонки, индексы, уникальная пара и внешние ключи debt_links — по каталогу PostgreSQL."""
    def read(sync_conn):
        insp = inspect(sync_conn)
        return (insp.get_columns("debt_links"), insp.get_indexes("debt_links"),
                insp.get_unique_constraints("debt_links"), insp.get_foreign_keys("debt_links"))

    async with engine.connect() as conn:
        columns, indexes, uniques, foreign_keys = await conn.run_sync(read)
    assert {c["name"]: c["nullable"] for c in columns} == {
        "id": False, "debt_id": False, "transaction_id": True,  # без операции — только legacy
        "role": False, "amount": False, "created_at": False,
    }
    assert {tuple(i["column_names"]) for i in indexes} >= {("debt_id",), ("transaction_id",)}
    assert [u["column_names"] for u in uniques] == [["debt_id", "transaction_id"]]
    assert {(tuple(fk["constrained_columns"]), fk["referred_table"], tuple(fk["referred_columns"]))
            for fk in foreign_keys} == {(("debt_id",), "debts", ("id",)),
                                        (("transaction_id",), "transactions", ("id",))}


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
