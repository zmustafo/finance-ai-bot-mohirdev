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
from types import ModuleType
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
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import bot.handlers as bot_handlers  # noqa: E402
import db.models  # noqa: E402,F401 — все модели в Base.metadata
from api import main as api_main  # noqa: E402
from api.deps import get_db, get_owner_id  # noqa: E402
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
PILOT_TABLES = ("debt_links", "debt_migration_log")  # их создаёт старт новой версии или --apply переноса
V090_USER_ID = 700000001  # вымышленный Telegram id
V090_T0 = datetime(2026, 11, 2, 10, 0)  # время первой записи базы v0.9.0
# Тип и категория операции долга по источнику — как их пишут бот и маршруты v0.9.0 (снимок, не текущий код)
V090_DEBT_OPERATIONS = {
    "debt_given": ("expense", "Долг выдан"), "debt_taken": ("income", "Долг получен"),
    "debt_returned": ("income", "Долг возвращён"), "debt_paid": ("expense", "Долг погашен"),
}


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
    # Параллельные прогоны: у каждой копии репо свой суффикс имён баз, иначе два pytest делят одни базы.
    suffix = os.environ.get("FINANCE_TEST_DB_SUFFIX", "")
    if suffix and not name.endswith(suffix):
        if not re.fullmatch(r"_[a-z0-9]+", suffix):
            raise RuntimeError(f"FINANCE_TEST_DB_SUFFIX — знак подчёркивания и строчные буквы или цифры, а не {suffix!r}")
        name += suffix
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
    """Вымышленные строки, как их пишет v0.9.0, — все девять видов из docs/ARCHITECTURE.md, раздел 3, и трудные
    случаи переноса: возврат из Mini App на две выдачи, переплаты, код валюты не из списка, удалённые записи,
    второй пользователь с тем же именем. paid_amount и статус — как их оставлял DebtRepository.mark_returned v0.9.0
    (метод удалён в 0.12.0: после сервиса долгов его никто не вызывал)."""
    t0 = V090_T0
    second, hour, day = timedelta(seconds=1), timedelta(hours=1), timedelta(days=1)
    a, b = V090_USER_ID, V090_USER_ID + 1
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
    def debt(user_id, direction, name, amount, currency, at, **extra) -> dict:
        return dict(user_id=user_id, direction=direction, person_name=name, amount=Decimal(amount),
                    currency=currency, created_at=at, **extra)

    def op(user_id, source, amount, currency, at, **extra) -> dict:
        tx_type, category = V090_DEBT_OPERATIONS[source]
        return {**dict(user_id=user_id, type=tx_type, amount=Decimal(amount), currency=currency, category=category,
                       source=source, date=at, created_at=at), **extra}

    sardor, olga, kamola, timur, nodira, jasur, dilshod, ulugbek, sardor_b, madina, lola = (
        t0 + k * hour for k in range(11))
    debts = [
        # вид 1: «📤 Расход» в боте — строка debts с описанием «Расход» (bot/handlers/debts.py). Вид 2: «📥 Приход»
        # вернул 200 000 и 50 000, операцию на 50 000 потом удалили (вид 8) — paid_amount остался 250 000
        debt(a, "they_owe", "Сардор", "500000", "UZS", sardor, description="Расход",
             paid_amount=Decimal("250000"), status="partial"),
        # вид 1: ИИ-разбор «взял в долг» — save_debt_from_parsed, со сроком и описанием
        debt(a, "i_owe", "Ольга", "200", "USD", olga, due_date=datetime(2026, 12, 20), description="на билеты"),
        # вид 4: «Новый человек» в Mini App — закрытая строка с суммой 0 (POST /api/debts/persons)
        debt(a, "they_owe", "Камола", "0", "UZS", kamola, status="closed"),
        # вид 1 и переплата вида 2: «📥 Приход» на 150 000 закрыл долг 100 000 — paid_amount не выше суммы долга
        debt(a, "they_owe", "Тимур", "100000", "UZS", timur, description="Расход",
             paid_amount=Decimal("100000"), status="closed"),
        # вид 3: «📥 Приход» без долга «мне должны» — долг «я должен» с описанием «Приход», в сумах
        debt(a, "i_owe", "Нодира", "80000", "UZS", nodira, description="Приход"),
        # вид 1 с кодом валюты не из списка: ИИ-разбор записал евро
        debt(a, "they_owe", "Жасур", "100", "EUR", jasur, description="за ужин"),
        # вид 6: POST /api/debts/; вид 7: POST /api/debts/{id}/pay на 150 000
        debt(a, "they_owe", "Дилшод", "400000", "UZS", dilshod, description="ремонт",
             paid_amount=Decimal("150000"), status="partial"),
        # вид 8: долг из бота удалён (DELETE /api/debts/{id}), его выдача осталась
        debt(a, "they_owe", "Улугбек", "60000", "UZS", ulugbek, description="Расход", is_active=False),
        # второй пользователь с тем же именем: долг из бота и «📥 Приход» на 30 000
        debt(b, "they_owe", "Сардор", "70000", "UZS", sardor_b, description="Расход",
             paid_amount=Decimal("30000"), status="partial"),
        # один долг из бота записан дважды за минуту — какая операция к какому долгу, однозначно не сказать
        debt(b, "they_owe", "Мадина", "10000", "UZS", madina, description="Расход"),
        debt(b, "they_owe", "Мадина", "10000", "UZS", madina + 30 * second, description="Расход"),
        # два открытых долга человека в боте: «📥 Приход» гасил самый новый открытый, без переноса на старый
        debt(b, "they_owe", "Лола", "50000", "UZS", lola, description="Расход",
             paid_amount=Decimal("20000"), status="partial"),
        debt(b, "they_owe", "Лола", "30000", "UZS", lola + hour, description="Расход",
             paid_amount=Decimal("30000"), status="closed"),
    ]
    transactions = [
        # вид 1: выдачи из бота — без person_name, имя только в описании
        op(a, "debt_given", "500000", "UZS", sardor + second, description="Дал в долг: Сардор"),
        op(a, "debt_taken", "200", "USD", olga + second, description="Взял в долг: Ольга"),
        op(a, "debt_given", "100000", "UZS", timur + second, description="Дал в долг: Тимур"),
        op(a, "debt_given", "100", "EUR", jasur + second, description="Дал в долг: Жасур"),
        op(a, "debt_given", "60000", "UZS", ulugbek + second, description="Дал в долг: Улугбек"),
        op(b, "debt_given", "70000", "UZS", sardor_b + second, description="Дал в долг: Сардор"),
        op(b, "debt_given", "10000", "UZS", madina + second, description="Дал в долг: Мадина"),
        op(b, "debt_given", "10000", "UZS", madina + 31 * second, description="Дал в долг: Мадина"),
        op(b, "debt_given", "50000", "UZS", lola + second, description="Дал в долг: Лола"),
        op(b, "debt_given", "30000", "UZS", lola + hour + second, description="Дал в долг: Лола"),
        op(b, "debt_returned", "40000", "UZS", t0 + 6 * day, description="Вернул долг: Лола"),
        op(b, "debt_returned", "20000", "UZS", t0 + 7 * day, description="Вернул долг: Лола"),
        # вид 2: «📥 Приход» на открытый долг — доход на всю введённую сумму, без person_name
        op(a, "debt_returned", "200000", "UZS", t0 + 2 * day, description="Вернул долг: Сардор"),
        op(a, "debt_returned", "50000", "UZS", t0 + 3 * day, description="Вернул долг: Сардор", is_active=False),
        op(a, "debt_returned", "150000", "UZS", t0 + 3 * day + hour, description="Вернул долг: Тимур"),
        op(b, "debt_returned", "30000", "UZS", t0 + 5 * day, description="Вернул долг: Сардор"),
        # вид 3: доход на ту же сумму, что долг «Приход»
        op(a, "debt_returned", "80000", "UZS", nodira + second, description="Вернул долг: Нодира"),
        # виды 6 и 7: маршруты пишут person_name; описание выдачи — из запроса, у возврата описания нет
        op(a, "debt_given", "400000", "UZS", dilshod + second, person_name="Дилшод", description="ремонт"),
        op(a, "debt_returned", "150000", "UZS", t0 + 4 * day, person_name="Дилшод"),
        # вид 5: долг из Mini App — только операции с person_name, строки debts нет (POST /api/debts/add_tx);
        # возврат 350 000 больше остатка первой выдачи — пойдёт на две; выдачу на 50 000 удалили (вид 8)
        op(a, "debt_given", "300000", "UZS", t0 + day, person_name="Бекзод"),
        # записана позже задним числом (date из запроса), с описанием
        op(a, "debt_given", "200000", "UZS", t0 + 2 * day, person_name="Бекзод", description="на телефон",
           created_at=t0 + 2 * day + 3 * hour),
        op(a, "debt_given", "50000", "UZS", t0 + 3 * day, person_name="Бекзод", is_active=False),
        op(a, "debt_returned", "100000", "UZS", t0 + 5 * day, person_name="Бекзод"),
        op(a, "debt_returned", "350000", "UZS", t0 + 6 * day, person_name="Бекзод"),
        # вид 5 «я должен» с переплатой: взял 50 долларов, вернул 70
        op(a, "debt_taken", "50", "USD", t0 + day, person_name="Азиз"),
        op(a, "debt_paid", "70", "USD", t0 + 3 * day, person_name="Азиз"),
        op(b, "debt_given", "300000", "UZS", t0 + day, person_name="Бекзод"),
        # возврат в Mini App человеку без выдачи
        op(a, "debt_returned", "25000", "UZS", t0 + 7 * day, person_name="Шахло"),
        # вид 9: возврат, который ИИ-разбор записал обычным доходом
        dict(user_id=a, type="income", amount=Decimal("40000"), currency="UZS", category="Прочее",
             description="Сардор вернул 40 000", date=t0 + 8 * day, created_at=t0 + 8 * day),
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


# --- Сценарии С1–С5 (docs/PRD.md, раздел 4): API Mini App и обработчики бота на базе fresh_engine ----------

SCENARIO_USER = 700000200  # вымышленный Telegram id: его данные видят API и бот в сценариях


@pytest.fixture
def scenario_sessions(fresh_engine):
    return async_sessionmaker(fresh_engine, expire_on_commit=False)


@pytest.fixture
async def api(scenario_sessions, make_client):
    """Клиент API на тестовой базе от имени SCENARIO_USER: подменены только база и проверка initData."""
    async def db():
        async with scenario_sessions() as session:
            yield session

    api_main.app.dependency_overrides[get_db] = db
    api_main.app.dependency_overrides[get_owner_id] = lambda: SCENARIO_USER
    async with make_client() as client:
        yield client


@pytest.fixture
def bot_db(scenario_sessions, monkeypatch):
    """Обработчики бота читают и пишут ту же тестовую базу: подмена async_session_maker во всех модулях
    bot/handlers, где он есть, — и в тех, что появятся. Обработчики тесты зовут напрямую, без Dispatcher."""
    for module in vars(bot_handlers).values():
        if isinstance(module, ModuleType) and hasattr(module, "async_session_maker"):
            monkeypatch.setattr(module, "async_session_maker", scenario_sessions)
