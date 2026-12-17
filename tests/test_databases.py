"""Тестовые базы PostgreSQL (F7): своя база с нуля и база формы v0.9.0 с вымышленными строками."""
import pytest
from sqlalchemy import inspect, text

from conftest import V090_MODEL_TABLES, own_db_url, v090_rows
from config.settings import settings
from db.base import Base


@pytest.mark.parametrize("name", ["finance_test", "postgres", "finance_bot", 'finance_test_x"; DROP'])
def test_fixtures_change_only_own_test_databases(name):
    """Защищает: фикстуры не создают и не удаляют finance_test и другие базы сервера — только свои finance_test_*."""
    with pytest.raises(RuntimeError):
        own_db_url(name)


def test_fixtures_refuse_a_server_other_than_this_machine(monkeypatch):
    """Защищает: если DATABASE_URL тестов укажет на другой сервер, фикстуры откажутся работать."""
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://postgres@db.example.com:5432/finance_test")
    with pytest.raises(RuntimeError):
        own_db_url("finance_test_fresh")


async def table_names(engine) -> set[str]:
    async with engine.connect() as conn:
        return set(await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names()))


async def scalar(engine, sql: str):
    async with engine.connect() as conn:
        return (await conn.execute(text(sql))).scalar_one()


@pytest.mark.anyio
async def test_fresh_database_has_every_model_table(fresh_engine):
    """Защищает: база с нуля — ровно таблицы моделей, и тест начинает с пустых таблиц."""
    assert await table_names(fresh_engine) == set(Base.metadata.tables)
    assert await scalar(fresh_engine, "SELECT count(*) FROM debts") == 0
    assert await scalar(fresh_engine, "SELECT count(*) FROM transactions") == 0


@pytest.mark.anyio
async def test_v090_database_is_shaped_like_running_v090(v090_engine):
    """Защищает: база формы v0.9.0 — таблицы его старта без debt_links и строки, какими их оставляет v0.9.0."""
    assert await table_names(v090_engine) == set(V090_MODEL_TABLES) | {"currency_cache"}

    for table, rows in v090_rows().items():
        assert await scalar(v090_engine, f"SELECT count(*) FROM {table}") == len(rows), table

    # вид 1: долг из бота — строка debts и операция выдачи без person_name, имя — только в описании
    assert await scalar(v090_engine, """
        SELECT count(*) FROM debts d JOIN transactions t
          ON t.user_id = d.user_id AND t.person_name IS NULL AND t.amount = d.amount
         AND t.description IN ('Дал в долг: ' || d.person_name, 'Взял в долг: ' || d.person_name)""") == 2
    # вид 4: человек без долга — закрытая строка debts с суммой 0
    assert await scalar(v090_engine,
                        "SELECT count(*) FROM debts WHERE amount = 0 AND status = 'closed'") == 1
    # вид 5: долг из Mini App — только операции с person_name, строки debts у человека нет
    assert await scalar(v090_engine, """
        SELECT count(DISTINCT t.person_name) FROM transactions t
         WHERE t.person_name IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM debts d WHERE d.user_id = t.user_id AND d.person_name = t.person_name)""") == 1
    # старт v0.9.0 уже прошёл: у кого есть телефон, тот зарегистрирован
    assert await scalar(v090_engine,
                        "SELECT count(*) FROM users WHERE phone <> '' AND NOT is_registered") == 0
