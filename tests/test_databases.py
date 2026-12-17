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
    # старт v0.9.0 уже прошёл: у кого есть телефон, тот зарегистрирован
    assert await scalar(v090_engine,
                        "SELECT count(*) FROM users WHERE phone <> '' AND NOT is_registered") == 0


# Старые записи по видам из docs/ARCHITECTURE.md, раздел 3, и случаи, на которых этап 1б проверяет перенос:
# название → запрос, который находит хотя бы одну такую запись в базе формы v0.9.0.
DEBT_SOURCES = "('debt_given', 'debt_taken', 'debt_returned', 'debt_paid')"
MINI_APP_PERSON = ("t.person_name IS NOT NULL AND NOT EXISTS "
                   "(SELECT 1 FROM debts d WHERE d.user_id = t.user_id AND d.person_name = t.person_name)")
V090_KINDS = {
    "вид 1 — долг из бота: строка debts и выдача без person_name, имя в описании": """
        SELECT count(*) FROM debts d JOIN transactions t ON t.user_id = d.user_id AND t.person_name IS NULL
           AND t.amount = d.amount AND t.currency = d.currency AND t.description =
               CASE d.direction WHEN 'they_owe' THEN 'Дал в долг: ' ELSE 'Взял в долг: ' END || d.person_name""",
    "вид 2 — возврат в боте: «Вернул долг: …» без person_name, paid_amount долга вырос": """
        SELECT count(*) FROM transactions t JOIN debts d ON d.user_id = t.user_id AND d.direction = 'they_owe'
           AND t.description = 'Вернул долг: ' || d.person_name AND d.paid_amount > 0
         WHERE t.source = 'debt_returned' AND t.person_name IS NULL""",
    "вид 3 — «Приход» без долга «мне должны»: долг «я должен» и доход на ту же сумму": """
        SELECT count(*) FROM debts d JOIN transactions t ON t.user_id = d.user_id AND t.source = 'debt_returned'
           AND t.description = 'Вернул долг: ' || d.person_name AND t.amount = d.amount
         WHERE d.direction = 'i_owe' AND d.description = 'Приход'""",
    "вид 4 — человек без долга: сумма 0, закрыт": "SELECT count(*) FROM debts WHERE amount = 0 AND status = 'closed'",
    "вид 5 — долг из Mini App: только операции с person_name": f"""
        SELECT count(*) FROM transactions t WHERE t.source IN {DEBT_SOURCES} AND {MINI_APP_PERSON}""",
    "вид 6 — POST /api/debts/: строка debts и выдача с person_name": """
        SELECT count(*) FROM debts d JOIN transactions t ON t.user_id = d.user_id AND t.person_name = d.person_name
           AND t.amount = d.amount AND t.source IN ('debt_given', 'debt_taken')""",
    "вид 7 — POST /api/debts/{id}/pay: возврат с person_name, paid_amount долга вырос": """
        SELECT count(*) FROM transactions t JOIN debts d ON d.user_id = t.user_id AND d.person_name = t.person_name
           AND d.paid_amount > 0 WHERE t.source IN ('debt_returned', 'debt_paid')""",
    "вид 8 — удалённый долг": "SELECT count(*) FROM debts WHERE NOT is_active",
    "вид 8 — удалённая операция": f"SELECT count(*) FROM transactions WHERE NOT is_active AND source IN {DEBT_SOURCES}",
    "вид 9 — возврат, записанный обычным доходом": """
        SELECT count(*) FROM transactions WHERE source IS NULL AND type = 'income' AND description ILIKE '%вернул%'""",
    "возврат из Mini App больше первой выдачи человека — пойдёт на две выдачи": f"""
        SELECT count(*) FROM transactions t WHERE t.source = 'debt_returned' AND {MINI_APP_PERSON}
           AND t.amount > (SELECT g.amount FROM transactions g WHERE g.user_id = t.user_id AND g.is_active
                              AND g.person_name = t.person_name AND g.source = 'debt_given'
                            ORDER BY g.date, g.id LIMIT 1)""",
    "переплата в боте: возврат больше долга": """
        SELECT count(*) FROM transactions t JOIN debts d ON d.user_id = t.user_id AND d.direction = 'they_owe'
           AND t.description = 'Вернул долг: ' || d.person_name AND t.amount > d.amount""",
    "переплата в Mini App: возвратов больше выдач": f"""
        SELECT count(*) FROM (SELECT 1 FROM transactions t WHERE t.is_active AND {MINI_APP_PERSON}
                               GROUP BY t.user_id, t.person_name, t.currency
                              HAVING sum(t.amount) FILTER (WHERE t.source IN ('debt_returned', 'debt_paid'))
                                   > sum(t.amount) FILTER (WHERE t.source IN ('debt_given', 'debt_taken'))) p""",
    "два открытых долга человека в боте и возврат «📥 Приход»": """
        SELECT count(*) FROM transactions t WHERE t.source = 'debt_returned' AND t.person_name IS NULL
           AND (SELECT count(*) FROM debts d WHERE d.user_id = t.user_id AND d.direction = 'they_owe'
                   AND t.description = 'Вернул долг: ' || d.person_name AND d.paid_amount > 0) > 1""",
    "долг с кодом валюты не из списка": "SELECT count(*) FROM debts WHERE currency NOT IN ('UZS', 'USD', 'RUB')",
    "долг второго пользователя с тем же именем": """
        SELECT count(*) FROM debts a JOIN debts b ON b.person_name = a.person_name AND b.user_id <> a.user_id""",
    "операция Mini App второго пользователя с тем же именем": """
        SELECT count(*) FROM transactions a JOIN transactions b ON b.person_name = a.person_name
           AND b.user_id <> a.user_id""",
}


@pytest.mark.anyio
async def test_v090_database_has_every_kind_of_old_record(v090_engine):
    """Защищает: в базе формы v0.9.0 есть все девять видов старых записей и трудные случаи — возврат из Mini App
    на две выдачи, переплаты, код валюты не из списка, второй пользователь с тем же именем: на ней этап 1б
    проверяет перенос (docs/PRD.md, критерии «Старые записи»)."""
    missing = [kind for kind, sql in V090_KINDS.items() if await scalar(v090_engine, sql) == 0]
    assert missing == []
