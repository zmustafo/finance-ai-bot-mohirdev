"""Общее для тестов: вымышленные настройки, клиент API, initData, подписанный тестовым токеном,
и свои тестовые базы PostgreSQL.

Настройки задаются до импорта приложения и перекрывают .env. Тесты не ходят в сеть, а из баз
создают, меняют и удаляют только свои базы finance_test_* на 127.0.0.1.
"""
import asyncio
import hashlib
import hmac
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import urlencode

TEST_BOT_TOKEN = "123:test-token"
os.environ.update({
    "BOT_TOKEN": TEST_BOT_TOKEN,
    "ANTHROPIC_API_KEY": "test-key",
    "DATABASE_URL": "postgresql+asyncpg://postgres@127.0.0.1:5432/finance_test",
    "DEBUG": "false",
    "WEBHOOK_URL": "",
    "WEBHOOK_SECRET": "",
    "ADMIN_ALLOWED_IPS": "",
    "ADMIN_SLUG": "",
    "ADMIN_PASSWORD": "",
    "FORWARDED_ALLOW_IPS": "",
    "MINI_APP_URL": "",
    "YANDEX_STT_API_KEY": "",
    "DB_ENCRYPTION_KEY": "",
})

import asyncpg  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import URL, make_url  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import db.models  # noqa: E402,F401 — все модели в Base.metadata
from api import main as api_main  # noqa: E402
from api.deps import get_db  # noqa: E402
from config.settings import settings  # noqa: E402
from core.security import ids as IDS  # noqa: E402
from db.base import Base  # noqa: E402

CLIENT_IP = "203.0.113.10"  # адреса из диапазонов для документации (RFC 5737)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def clean_state():
    """Каждый тест начинает с пустой памятью IDS и лимита и без подмен зависимостей."""
    def clean():
        for store in (IDS._auth_failures, IDS._blocked_ips, IDS._scan_hits, api_main._rate_store):
            store.clear()
        IDS._next_sweep = 0.0
        api_main._next_rate_sweep = 0.0
        api_main.app.dependency_overrides.clear()

    clean()
    yield
    clean()


@pytest.fixture
def make_client():
    """Клиент API: запросы приходят с адреса ip, как от соединения с этого адреса."""
    def make(ip: str = CLIENT_IP, app=None) -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=app or api_main.app, client=(ip, 50000))
        return httpx.AsyncClient(transport=transport, base_url="http://test")
    return make


def sign_init_data(user_id: int = 42, auth_date: int | None = None) -> str:
    """initData по алгоритму из документации Telegram, подписанный тестовым токеном бота.

    auth_date — когда Telegram выдал подпись; по умолчанию сейчас.
    """
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "test-query",
        "user": json.dumps({"id": user_id, "first_name": "Test"}),
    }
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", TEST_BOT_TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture
def init_data():
    return sign_init_data()


@pytest.fixture
def no_db():
    """Подмена базы для запросов, которым база не нужна: любое обращение к ней — ошибка теста."""
    db = MagicMock()
    db.execute = AsyncMock(side_effect=AssertionError("запрос не должен обращаться к базе"))
    api_main.app.dependency_overrides[get_db] = lambda: db
    return db


# --- Свои тестовые базы PostgreSQL (этап 1а, F7) -------------------------------------------
# Сервер — из DATABASE_URL тестов (выше). К базе из адреса (finance_test) только подключаемся,
# чтобы создать и удалить свои базы; сами меняем только базы finance_test_* на 127.0.0.1.

OWN_DB_NAME = re.compile(r"finance_test_[a-z0-9_]+")

# Снимок: таблицы моделей v0.9.0. Таблицы пилота сюда не входят — их создаёт старт новой версии.
# shortcut: колонки и индексы этих таблиц берутся из текущих моделей, команды старта — из START_SQL;
# верно, пока этапы их не меняют. Изменят — заморозить схему v0.9.0 снимком (pg_dump --schema-only).
V090_MODEL_TABLES = (
    "bot_messages", "broadcast_logs", "broadcasts", "budgets", "chat_messages", "credits", "debts",
    "deposits", "goals", "reports", "saved_payments", "transactions", "user_sessions", "users",
)
V090_USER_ID = 700000001  # вымышленный Telegram id


def server_url() -> URL:
    """Адрес тестового сервера; отказ, если это не этот компьютер: настоящая база не пострадает."""
    url = make_url(settings.database_url)
    if url.host != "127.0.0.1":
        raise RuntimeError(f"тестовые базы — только на 127.0.0.1, а в DATABASE_URL тестов — {url.host}")
    return url


def own_db_url(name: str) -> URL:
    """Адрес своей тестовой базы; отказ для любого имени не finance_test_…: их можно менять и удалять."""
    if not OWN_DB_NAME.fullmatch(name):
        raise RuntimeError(f"тесты меняют только свои базы finance_test_*, а не {name!r}")
    return server_url().set(database=name)


async def _admin(*statements: str) -> None:
    """CREATE и DROP DATABASE: asyncpg выполняет каждую команду сразу, вне транзакции."""
    url = server_url()
    conn = await asyncpg.connect(host=url.host, port=url.port, user=url.username,
                                 password=url.password, database=url.database)
    try:
        for sql in statements:
            await conn.execute(sql)
    finally:
        await conn.close()


async def _drop(name: str) -> None:
    """WITH (FORCE) закрывает соединения, которые ещё открыты к базе, и удаляет её."""
    await _admin(f'DROP DATABASE IF EXISTS "{own_db_url(name).database}" WITH (FORCE)')


async def _build(name: str, fill) -> None:
    """Создаёт базу заново и заполняет её функцией fill в одной транзакции."""
    url = own_db_url(name)
    await _drop(name)
    await _admin(f'CREATE DATABASE "{url.database}"')
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await fill(conn)
    finally:
        await engine.dispose()


def _run(coro) -> None:
    """Корутина в своём цикле событий в отдельном потоке: не мешает циклу, в котором идут тесты."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, coro).result()


async def _create_model_tables(conn) -> None:
    await conn.run_sync(Base.metadata.create_all)


def v090_rows() -> dict[str, list[dict]]:
    """Вымышленные строки, как их пишет v0.9.0, — по видам из docs/ARCHITECTURE.md, раздел 3.

    Сейчас виды 1, 4 и 5; этап 1б добавит остальные.
    """
    t0 = datetime(2026, 11, 2, 10, 0)
    second = timedelta(seconds=1)
    users = [
        # поделился телефоном в боте — UserRepository.create_registered
        dict(telegram_id=V090_USER_ID, phone="+998900000001", first_name="Тест", lang="ru",
             is_registered=True, is_bot_blocked=False, last_seen_at=t0, created_at=t0),
        # строка из версии до колонки is_registered: телефон есть, регистрацию ставит UPDATE старта
        dict(telegram_id=V090_USER_ID + 1, phone="+998900000002", first_name="Давний", lang="uz",
             is_registered=False, created_at=t0),
        # нажал /start без телефона — UserRepository.get_or_create
        dict(telegram_id=V090_USER_ID + 2, first_name="Гость", lang="ru",
             is_registered=False, is_bot_blocked=False, last_seen_at=t0, created_at=t0),
    ]
    sardor, olga, kamola = t0, t0 + timedelta(hours=1), t0 + timedelta(hours=2)
    debts = [
        # вид 1: «📤 Расход» в боте — строка debts с описанием «Расход» (bot/handlers/debts.py)
        dict(user_id=V090_USER_ID, direction="they_owe", person_name="Сардор", amount=Decimal("500000"),
             currency="UZS", description="Расход", created_at=sardor),
        # вид 1: ИИ-разбор «взял в долг» — save_debt_from_parsed, со сроком и описанием
        dict(user_id=V090_USER_ID, direction="i_owe", person_name="Ольга", amount=Decimal("200"),
             currency="USD", due_date=datetime(2026, 12, 20), description="на билеты", created_at=olga),
        # вид 4: «Новый человек» в Mini App — закрытая строка с суммой 0 (POST /api/debts/persons)
        dict(user_id=V090_USER_ID, direction="they_owe", person_name="Камола", amount=Decimal("0"),
             currency="UZS", status="closed", created_at=kamola),
    ]
    transactions = [
        # вид 1: операции выдачи из бота — без person_name, имя только в описании
        dict(user_id=V090_USER_ID, type="expense", amount=Decimal("500000"), currency="UZS",
             category="Долг выдан", description="Дал в долг: Сардор", source="debt_given",
             date=sardor + second, created_at=sardor + second),
        dict(user_id=V090_USER_ID, type="income", amount=Decimal("200"), currency="USD",
             category="Долг получен", description="Взял в долг: Ольга", source="debt_taken",
             date=olga + second, created_at=olga + second),
        # вид 5: долг из Mini App — только операции с person_name, строки debts нет (POST /api/debts/add_tx)
        dict(user_id=V090_USER_ID, type="expense", amount=Decimal("300000"), currency="UZS",
             category="Долг выдан", source="debt_given", person_name="Бекзод",
             date=t0 + timedelta(days=1), created_at=t0 + timedelta(days=1)),
        dict(user_id=V090_USER_ID, type="income", amount=Decimal("100000"), currency="UZS",
             category="Долг возвращён", source="debt_returned", person_name="Бекзод",
             date=t0 + timedelta(days=5), created_at=t0 + timedelta(days=5)),
    ]
    return {"users": users, "debts": debts, "transactions": transactions}


async def _fill_v090(conn) -> None:
    """Старт v0.9.0 (create_all его моделей и START_SQL), строки, как он их пишет, и следующий старт:
    строки становятся такими, какими их оставляет прошедший старт (его UPDATE users)."""
    tables = [Base.metadata.tables[name] for name in V090_MODEL_TABLES]
    await conn.run_sync(Base.metadata.create_all, tables=tables)
    for sql in api_main.START_SQL:
        await conn.execute(text(sql))
    for table, rows in v090_rows().items():
        for row in rows:
            await conn.execute(Base.metadata.tables[table].insert().values(**row))
    for sql in api_main.START_SQL:
        await conn.execute(text(sql))


@pytest.fixture(scope="session")
def fresh_db_url():
    """База с нуля: схема всех моделей создаётся заново перед прогоном, после прогона база удаляется."""
    url = own_db_url("finance_test_fresh")
    _run(_build(url.database, _create_model_tables))
    yield url
    _run(_drop(url.database))


@pytest.fixture
async def fresh_engine(fresh_db_url):
    """Движок базы с нуля; каждый тест начинает с пустых таблиц (DELETE быстрее TRUNCATE на малых таблицах)."""
    engine = create_async_engine(fresh_db_url, poolclass=NullPool)
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):  # сначала таблицы со ссылками
            await conn.execute(table.delete())
    yield engine
    await engine.dispose()


@pytest.fixture
def v090_db_url():
    """База формы v0.9.0 — какой её оставляет работающий v0.9.0; для каждого теста строится заново."""
    url = own_db_url("finance_test_v090")
    _run(_build(url.database, _fill_v090))
    yield url
    _run(_drop(url.database))


@pytest.fixture
async def v090_engine(v090_db_url):
    engine = create_async_engine(v090_db_url, poolclass=NullPool)
    yield engine
    await engine.dispose()
