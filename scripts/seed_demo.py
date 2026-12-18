"""Демо-данные для своего компьютера и снимков Mini App: вымышленный пользователь «Демо», его операции текущего
месяца и долги из прототипа docs/design/dolgi-prototype.html (массивы PEOPLE, DEBTS, PAYS).

    python -m scripts.seed_demo            база finance_demo на 127.0.0.1; нет базы — создаётся, таблицы — как старт API
    python -m scripts.seed_demo --url URL  другая своя база: только 127.0.0.1, имя finance_demo или finance_test_*
                                           и адрес без параметров запроса (?…); пароль — в PGPASSWORD

На сервер не попадает. Повторный запуск удаляет прежние записи демо-пользователя и пишет их заново — то же
состояние без дублей; записи других пользователей не трогает. Долги — только сервисом core/services/debts.py
(связи и одна транзакция — как у бота), операции — функцией эндпоинта POST /api/transactions/.
"""
import argparse
import asyncio
import os
import re
import sys
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Optional

DEMO_DB_URL = "postgresql+asyncpg://postgres@127.0.0.1:5432/finance_demo"
# Настройки приложения — вымышленные, как в tests/conftest.py: настоящие ключи и база из .env скрипту не нужны.
# setdefault — в тестах их уже задал conftest.py, и импорт скрипта их не меняет.
DEMO_ENV = {
    "BOT_TOKEN": "123:test-token", "ANTHROPIC_API_KEY": "test-key", "DATABASE_URL": DEMO_DB_URL, "DEBUG": "false",
    "WEBHOOK_URL": "", "WEBHOOK_SECRET": "", "ADMIN_ALLOWED_IPS": "", "ADMIN_SLUG": "", "ADMIN_PASSWORD": "",
    "FORWARDED_ALLOW_IPS": "", "MINI_APP_URL": "", "YANDEX_STT_API_KEY": "", "DB_ENCRYPTION_KEY": "",
}
for _key, _value in DEMO_ENV.items():
    os.environ.setdefault(_key, _value)

from sqlalchemy import delete, or_, select, text  # noqa: E402
from asyncpg import InterfaceError, PostgresError  # noqa: E402
from sqlalchemy.engine import URL, make_url  # noqa: E402
from sqlalchemy.exc import ArgumentError, DBAPIError  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from api.main import START_SQL  # noqa: E402
from api.routers.transactions import TransactionCreate, create_transaction  # noqa: E402
from core.services.debts import CURRENCIES, debt_totals, issue_debt, repay_debts  # noqa: E402
from core.utils.tz import today_tashkent  # noqa: E402
from db.base import Base  # noqa: E402
from db.models import Debt, DebtLink, Transaction, User  # noqa: E402

DEMO_USER_ID = 700000100  # вымышленный Telegram id
ALLOWED_DB_NAME = re.compile(r"finance_demo|finance_test_[a-z0-9_]+")  # своя демо-база или своя база тестов

# Операции месяца: (дней до дня запуска, тип, сумма в UZS, категория бота, описание) — вымышленные
OPERATIONS = (
    (17, "expense", 210_000, "Коммуналка и связь", "Свет и газ"),
    (16, "expense", 420_000, "Еда и рестораны", "Продукты на неделю"),
    (15, "income", 6_500_000, "Зарплата", "Зарплата за ноябрь"),
    (14, "expense", 150_000, "Коммуналка и связь", "Интернет"),
    (13, "expense", 300_000, "Спорт", "Абонемент в зал"),
    (12, "expense", 45_000, "Транспорт", "Такси"),
    (11, "expense", 850_000, "Одежда и обувь", "Зимняя куртка"),
    (10, "expense", 180_000, "Еда и рестораны", "Обед с коллегами"),
    (9, "income", 1_200_000, "Фриланс", "Логотип для кофейни"),
    (8, "expense", 600_000, "Образование", "Курс английского"),
    (7, "expense", 250_000, "Транспорт", "Бензин"),
    (6, "expense", 90_000, "Развлечения", "Кино"),
    (5, "expense", 75_000, "Здоровье", "Аптека"),
    (4, "income", 300_000, "Подарок", "Подарок на день рождения"),
    (4, "expense", 260_000, "Еда и рестораны", "Продукты"),
    (3, "expense", 450_000, "Покупки", "Наушники"),
    (2, "expense", 80_000, "Красота и уход", "Стрижка"),
    (2, "expense", 60_000, "Коммуналка и связь", "Мобильная связь"),
    (1, "income", 150_000, "Инвестиции", "Проценты по вкладу"),
    (1, "expense", 95_000, "Дом и ремонт", "Лампочки"),
    (0, "expense", 35_000, "Еда и рестораны", "Кофе"),
)
# Долги и возвраты прототипа в его порядке дат: ("issue", человек, направление, сумма, валюта, срок в днях от дня
# запуска или None, описание) и ("repay", человек, направление, сумма, валюта). Лола в прототипе без долгов.
DEBTS = (
    ("issue", "Жасур", "they_owe", "150000", "UZS", None, None),
    ("repay", "Жасур", "they_owe", "150000", "UZS"),
    ("issue", "Тимур", "they_owe", "2000000", "UZS", 14, "на ремонт"),
    ("issue", "Нодира", "i_owe", "50", "USD", 0, None),
    ("issue", "Азиз", "they_owe", "200000", "UZS", 5, None),
    ("issue", "Тимур", "they_owe", "100", "USD", None, None),
    ("repay", "Тимур", "they_owe", "500000", "UZS"),
    ("issue", "Камола", "i_owe", "2000", "RUB", 32, None),
)


class Refused(RuntimeError):
    """Отказ: база не своя — к ней не подключались, в ней ничего не изменилось."""


class NoAccess(RuntimeError):
    """К своей базе не подключиться или в ней нет прав: одна строка — адрес без пароля и что делать."""


def demo_url(url) -> URL:
    """Адрес своей базы для демо-данных; отказ для другого хоста или имени — как проверка в tests/conftest.py —
    и для адреса с параметрами запроса: подключение должно идти туда, куда указывают хост и имя базы. Адрес, который
    не разобрать или с портом вне 1–65535, — тоже отказ. Строки отказа говорят, что разрешено, и не повторяют частей
    адреса: в неверно записанном адресе в хосте или имени базы может оказаться кусок пароля."""
    try:
        url = make_url(url)
        if url.port is not None and not 1 <= url.port <= 65535:
            raise ValueError("порт вне 1–65535")
    except (ArgumentError, ValueError):
        raise Refused("адрес базы не разобрать — нужен вида "
                      "postgresql+asyncpg://postgres@127.0.0.1:5432/finance_demo") from None
    if url.query:
        raise Refused("демо-данные — только по адресу без параметров запроса (?…)")
    if url.host != "127.0.0.1":
        raise Refused("демо-данные — только в базе на 127.0.0.1")
    if not ALLOWED_DB_NAME.fullmatch(url.database or ""):
        raise Refused("демо-данные — только в базе finance_demo или finance_test_*")
    return url.set(drivername="postgresql+asyncpg")


async def _prepare_database(url: URL) -> None:
    """Нет базы — создаёт её через служебную базу postgres того же сервера; имя уже проверено в demo_url. Таблицы —
    при каждом запуске, как старт API: create_all и START_SQL повторяемы, поэтому прерванный первый запуск
    и новая колонка после засева следующий запуск не ломают."""
    server = create_async_engine(url.set(database="postgres"), poolclass=NullPool, isolation_level="AUTOCOMMIT")
    try:
        async with server.connect() as conn:
            if not await conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"),
                                     {"name": url.database}):
                await conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        await server.dispose()
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            for sql in START_SQL:
                await conn.execute(text(sql))
    finally:
        await engine.dispose()


# Что не так с подключением, по коду SQLSTATE ответа сервера
ACCESS_PROBLEMS = {
    "28P01": "пароль не подошёл или пользователя {user} нет — пароль задай в PGPASSWORD",
    "28000": "пользователя {user} нет или вход ему закрыт",
    "42501": "у пользователя {user} не хватает прав: создать базу {database} или менять в ней таблицы "
             "другого владельца",
}


def access_hint(url: URL, error: BaseException) -> str:
    """Одна строка вместо трассировки: адрес без пароля, что не так и где сказано, что делать."""
    if isinstance(error, OSError):
        problem = f"сервер {url.host}:{url.port or 5432} не отвечает — запусти PostgreSQL"
    else:
        orig = getattr(error, "orig", None)
        state = getattr(error, "sqlstate", None) or getattr(orig, "sqlstate", None)
        template = ACCESS_PROBLEMS.get(state)
        first_line = (str(orig or error).strip().splitlines() or [type(error).__name__])[0]
        problem = template.format(user=url.username, database=url.database) if template else first_line
    return (f"Нет доступа к базе {url.render_as_string(hide_password=True)}: {problem}. "
            "Что делать — README.md, раздел «Демо-данные».")


async def _reset_user(session: AsyncSession) -> None:
    """Удаляет прежние записи демо-пользователя запросами по его id (удаление в сервисе мягкое — строки остались бы)
    и пишет его заново: зарегистрирован и прошёл онбординг — Mini App сразу показывает главную."""
    debts = select(Debt.id).where(Debt.user_id == DEMO_USER_ID)
    operations = select(Transaction.id).where(Transaction.user_id == DEMO_USER_ID)
    await session.execute(delete(DebtLink).where(or_(DebtLink.debt_id.in_(debts),
                                                     DebtLink.transaction_id.in_(operations))))
    for table in reversed(Base.metadata.sorted_tables):
        if "user_id" in table.c:
            await session.execute(table.delete().where(table.c.user_id == DEMO_USER_ID))
    await session.execute(delete(User).where(User.telegram_id == DEMO_USER_ID))
    session.add(User(telegram_id=DEMO_USER_ID, first_name="Демо", lang="ru", is_registered=True, onboarding_done=True))
    await session.commit()


async def _write_operations(session: AsyncSession) -> None:
    """Операции текущего месяца, не позже дня запуска, — той же функцией, что эндпоинт создания операции."""
    today = today_tashkent()
    for days_ago, kind, amount, category, description in OPERATIONS:
        day = max(today.replace(day=1), today - timedelta(days=days_ago))
        body = TransactionCreate(type=kind, amount=amount, category=category, description=description, date=day)
        await create_transaction(body, db=session, user_id=DEMO_USER_ID)


async def _write_debts(session: AsyncSession) -> None:
    """Долги и возвраты — только сервисом долгов: долг, операция и связи — одной транзакцией, как у бота."""
    today = today_tashkent()
    for action, person, direction, amount, currency, *rest in DEBTS:
        common = {"user_id": DEMO_USER_ID, "direction": direction, "person_name": person,
                  "amount": Decimal(amount), "currency": currency}
        if action == "repay":
            await repay_debts(session, **common)
            continue
        due_days, description = rest
        due = None if due_days is None else datetime.combine(today + timedelta(days=due_days), time.min)
        await issue_debt(session, **common, due_date=due, description=description)


def _money(totals: dict, direction: str) -> str:
    parts = [f"{totals[(direction, cur)]:,.0f} {cur}".replace(",", " ") for cur in CURRENCIES
             if (direction, cur) in totals]
    return ", ".join(parts) or "нет"


async def seed(url=DEMO_DB_URL) -> str:
    """Пишет демо-данные в свою базу url; возвращает отчёт. Чужая база — Refused до подключения к ней;
    к своей не подключиться или нет прав — NoAccess."""
    url = demo_url(url)
    try:
        await _prepare_database(url)
    except (OSError, PostgresError, InterfaceError, DBAPIError) as error:
        raise NoAccess(access_hint(url, error)) from None
    engine = create_async_engine(url, poolclass=NullPool, hide_parameters=True)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            await _reset_user(session)
            await _write_operations(session)
            await _write_debts(session)
            totals = await debt_totals(session, user_id=DEMO_USER_ID)
    finally:
        await engine.dispose()
    return "\n".join([
        f"База: {url.render_as_string(hide_password=True)}",
        f"Пользователь «Демо», Telegram id {DEMO_USER_ID}: операций месяца — {len(OPERATIONS)}, "
        f"долгов — {sum(row[0] == 'issue' for row in DEBTS)}, возвратов — {sum(row[0] == 'repay' for row in DEBTS)}",
        f"Мне должны: {_money(totals, 'they_owe')}. Я должен: {_money(totals, 'i_owe')}.",
    ])


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m scripts.seed_demo",
                                     description="Демо-данные Mini App на своём компьютере (не для сервера).")
    parser.add_argument("--url", default=DEMO_DB_URL,
                        help="своя база: 127.0.0.1 и имя finance_demo или finance_test_* (по умолчанию finance_demo)")
    args = parser.parse_args(argv)
    try:
        print(asyncio.run(seed(args.url)))
    except (Refused, NoAccess) as stop:
        sys.exit(str(stop))


if __name__ == "__main__":
    main()
