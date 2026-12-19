"""Демо-данные (scripts/seed_demo.py): итоги долгов прототипа, повторный запуск без дублей, записи других
пользователей на месте, отказ для чужой базы, адреса с параметрами запроса и адреса, который не разобрать, одна
понятная строка вместо трассировки, когда к базе не подключиться или не хватает прав, схема при каждом запуске.
База — своя finance_test_fresh из tests/conftest.py; тест схемы портит свою отдельную базу."""
import re
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from conftest import _build, _drop, own_db_url
from core.services.debts import debt_totals, issue_debt
from core.utils.tz import today_tashkent
from db.base import Base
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


async def other_rows(sessions) -> tuple[int, int, int]:
    """Операции, долги и связи другого пользователя."""
    queries = (
        select(func.count()).select_from(Transaction).where(Transaction.user_id == OTHER_USER),
        select(func.count()).select_from(Debt).where(Debt.user_id == OTHER_USER),
        select(func.count()).select_from(DebtLink).join(Debt).where(Debt.user_id == OTHER_USER),
    )
    async with sessions() as session:
        return tuple([await session.scalar(query) for query in queries])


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
    """Повторный запуск — те же итоги и то же число записей, без дублей; долг другого пользователя, выданный
    сервисом, — долг, операция и связь — на месте."""
    async with sessions() as session:
        await issue_debt(session, user_id=OTHER_USER, direction="they_owe", person_name="Сосед",
                         amount=Decimal("1000"), currency="UZS")
    before = await other_rows(sessions)

    await seed_demo.seed(fresh_db_url)
    first = (await totals(sessions), await demo_rows(sessions))
    await seed_demo.seed(fresh_db_url)

    # 21 операция месяца и по операции на каждую из 8 выдач и возвратов; у каждой выдачи и возврата — одна связь
    assert first == (PROTOTYPE_TOTALS, {"users": 1, "transactions": 29, "debts": 6, "debt_links": 8})
    assert (await totals(sessions), await demo_rows(sessions)) == first
    assert before == (1, 1, 1)
    assert await other_rows(sessions) == before


@pytest.mark.anyio
@pytest.mark.parametrize("change", [{"host": "localhost"}, {"database": "finance_test"},
                                    {"query": {"timeout": "10"}}])
async def test_refuses_other_host_database_or_query(fresh_db_url, sessions, change):
    """Чужой хост, имя базы или адрес с параметрами запроса — отказ до подключения; localhost и адрес
    с параметром ведут в ту же базу — в ней ничего не появилось."""
    with pytest.raises(seed_demo.Refused):
        await seed_demo.seed(fresh_db_url.set(**change))

    assert await demo_rows(sessions) == {"users": 0, "transactions": 0, "debts": 0, "debt_links": 0}


class FakePostgresError(Exception):
    """Ошибка сервера с кодом SQLSTATE — как у asyncpg."""

    def __init__(self, sqlstate: str):
        super().__init__("сообщение сервера")
        self.sqlstate = sqlstate


@pytest.mark.parametrize("error, reason", [
    (ConnectionRefusedError(), "не отвечает"),
    (FakePostgresError("28P01"), "PGPASSWORD"),
    (FakePostgresError("28000"), "пользователя postgres нет"),
    (FakePostgresError("42501"), "не хватает прав: создать базу finance_demo или менять в ней таблицы"),
])
def test_access_hint_is_one_line_without_password(error, reason):
    """Нет подключения, пароль, пользователь или права — одна строка: адрес без пароля и что делать."""
    url = seed_demo.demo_url("postgresql+asyncpg://postgres:secret@127.0.0.1:5432/finance_demo")

    hint = seed_demo.access_hint(url, error)

    assert reason in hint and "@127.0.0.1:5432/finance_demo" in hint and "README" in hint
    assert "secret" not in hint and "\n" not in hint


@pytest.mark.anyio
async def test_unreachable_server_gives_one_line(fresh_db_url):
    """Сервер не отвечает — отказ одной строкой, а не трассировка."""
    with pytest.raises(seed_demo.NoAccess, match="не отвечает"):
        await seed_demo.seed(fresh_db_url.set(port=1))


@pytest.mark.anyio
async def test_no_rights_on_tables_of_existing_database_gives_one_line(fresh_db_url, monkeypatch):
    """Нет прав не только на создание базы, но и на таблицы уже существующей базы, которыми владеет другой
    пользователь, — та же одна строка. Ошибка 42501 подменена: роли PostgreSQL тест не создаёт."""
    monkeypatch.setattr(seed_demo, "START_SQL",
                        ("DO $$ BEGIN RAISE EXCEPTION 'нет прав' USING ERRCODE = '42501'; END $$",))

    with pytest.raises(seed_demo.NoAccess, match="не хватает прав: создать базу .* или менять в ней таблицы"):
        await seed_demo.seed(fresh_db_url)


@pytest.mark.parametrize("url", ["://postgres:secret@127.0.0.1/finance_demo",
                                 "postgresql+asyncpg://postgres:secret@127.0.0.1:port/finance_demo",
                                 "postgresql+asyncpg://postgres:secret@127.0.0.1:99999/finance_demo",
                                 "postgresql+asyncpg://postgres:secret@127.0.0.1:0/finance_demo",
                                 "postgresql+asyncpg://postgres:secret@127.0.0.1:65536/finance_demo"])
def test_unparseable_address_refused_in_one_line_without_password(url, monkeypatch):
    """Адрес, который не разобрать, — отказ одной строкой до подключения, без пароля из адреса и без трассировки."""
    monkeypatch.setattr(seed_demo, "create_async_engine", lambda *args, **kwargs: pytest.fail("подключение до отказа"))

    with pytest.raises(SystemExit) as stop:
        seed_demo.main(["--url", url])

    message = str(stop.value.code)
    assert "не разобрать" in message and "secret" not in message and "\n" not in message


@pytest.mark.anyio
async def test_existing_database_without_part_of_schema_is_repaired():
    """База уже есть, но без колонки, которую добавляет START_SQL, — прерванный первый запуск или колонка, появившаяся
    после засева: засев проходит и возвращает её, потому что схему выполняет при каждом запуске, как старт API.
    База — своя finance_test_seed_schema, а не общая finance_test_fresh: тест её портит."""
    name = "finance_test_seed_schema"

    async def without_column(conn) -> None:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text("ALTER TABLE users DROP COLUMN onboarding_done"))

    await _build(name, without_column)
    try:
        report = await seed_demo.seed(own_db_url(name))

        engine = create_async_engine(own_db_url(name), poolclass=NullPool)
        try:
            async with engine.connect() as conn:
                column = await conn.scalar(text("SELECT 1 FROM information_schema.columns "
                                                "WHERE table_name = 'users' AND column_name = 'onboarding_done'"))
        finally:
            await engine.dispose()
        assert column == 1
        assert "Мне должны: 1 700 000 UZS, 100 USD." in report
    finally:
        await _drop(name)


@pytest.mark.parametrize("password, allowed", [
    ("abc@def/ghi＠jkl", "только в базе на 127.0.0.1"),
    ("abc@127.0.0.1/def＠ghi", "только в базе finance_demo или finance_test_*"),
])
def test_refusal_names_what_is_allowed_without_password_pieces(password, allowed):
    """Адрес ломает только обычный @ (U+0040): разбор берёт пароль до первого @, а остаток относит к хосту
    и имени базы. Знак / адрес не ломает, а решает, какая часть остатка уйдёт в хост, а какая — в имя базы: отказ
    в первом случае — по хосту, во втором — по имени базы. Полноширинный ＠ (U+FF20) не ломает ничего — здесь он
    только режет пароль на куски. Отказ говорит, что разрешено, и не повторяет частей адреса — ни одного куска пароля."""
    url = f"postgresql+asyncpg://postgres:{password}@127.0.0.1:5432/finance_demo"

    with pytest.raises(seed_demo.Refused) as refused:
        seed_demo.demo_url(url)

    message = str(refused.value)
    pieces = [piece for piece in re.split("[@＠/]", password) if len(piece) >= 3]
    assert allowed in message
    assert [piece for piece in pieces if piece in message] == []
