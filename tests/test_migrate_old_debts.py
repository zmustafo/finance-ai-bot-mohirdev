"""Перенос старых записей (этап 1б, F2): db/migrate_old_debts.py на базе формы v0.9.0 со всеми девятью видами
(docs/ARCHITECTURE.md, раздел 3, «Старые записи»). Скрипт запускается только на тестовых базах finance_test_*."""
import re
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Optional

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from conftest import PILOT_TABLES, V090_DEBT_OPERATIONS, V090_T0, V090_USER_ID
from core.services import debts as service
from db import migrate_old_debts as migrate
from db.base import Base
from db.models import Debt, DebtLink, Transaction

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
# Возврат части на перенесённые долги: пользователь, направление, человек, сумма, валюта — виды 1 и 2, вид 1
# из ИИ-разбора, виды 3, 5, 6 и 7, второй пользователь, человек с двумя долгами, долг с кодом валюты не из
# списка — в его валюте (вопрос 41)
REPAYMENTS = [
    (A, "they_owe", "Сардор", D(50000), "UZS"),
    (A, "i_owe", "Ольга", D(50), "USD"),
    (A, "i_owe", "Нодира", D(30000), "UZS"),
    (A, "they_owe", "Бекзод", D(20000), "UZS"),
    (A, "they_owe", "Дилшод", D(100000), "UZS"),
    (B, "they_owe", "Сардор", D(10000), "UZS"),
    (B, "they_owe", "Лола", D(5000), "UZS"),
    (A, "they_owe", "Жасур", D(10), "EUR"),
]
# Отчёт пробного прогона этой базы: начало заголовка раздела → его пункты. Номера — по порядку строк в conftest.py
DRY_RUN_REPORT = {
    "Несвязанное": [
        "долг №10 (пользователь 700000002): Мадина — мне должны 10 000 UZS — неоднозначно: подходят операции №7, №8",
        "долг №11 (пользователь 700000002): Мадина — мне должны 10 000 UZS — неоднозначно: подходят операции №7, №8",
        "операция №7 (пользователь 700000002, 02.11.2026): «Дал в долг: Мадина» — дал в долг 10 000 UZS — "
        "неоднозначно: подходит к долгам №10, №11",
        "операция №8 (пользователь 700000002, 02.11.2026): «Дал в долг: Мадина» — дал в долг 10 000 UZS — "
        "неоднозначно: подходит к долгам №10, №11",
        "операция №28 (пользователь 700000001, 09.11.2026): Шахло — мне вернули 25 000 UZS — "
        "возврат без выдачи: у человека нет долга с остатком",
    ],
    "Переплаты": [
        "операция №11 (пользователь 700000002, 08.11.2026): «Вернул долг: Лола» — мне вернули 40 000 UZS — "
        "связано 30 000, сверх долга 10 000",
        "операция №15 (пользователь 700000001, 05.11.2026): «Вернул долг: Тимур» — мне вернули 150 000 UZS — "
        "связано 100 000, сверх долга 50 000",
        "операция №26 (пользователь 700000001, 05.11.2026): Азиз — я вернул 70 USD — связано 50, сверх долга 20",
    ],
    "Коды валют не из списка": ["долг №6 (пользователь 700000001): Жасур — мне должны 100 EUR"],
    "Долги, где найденных возвратов больше или меньше paid_amount": [
        "долг №1 (пользователь 700000001): Сардор — мне должны 500 000 UZS — погашено 250 000, найдено возвратов "
        "200 000: меньше на 50 000, разница — связью legacy",
        "долг №4 (пользователь 700000001): Тимур — мне должны 100 000 UZS — погашено 100 000, найдено возвратов "
        "150 000: больше на 50 000, сверх долга — переплата",
        "долг №13 (пользователь 700000002): Лола — мне должны 30 000 UZS — погашено 30 000, найдено возвратов "
        "40 000: больше на 10 000, сверх долга — переплата",
        "новый долг вида 5 (пользователь 700000001): Азиз — я должен 50 USD — погашено 50, найдено возвратов 70: "
        "больше на 20, сверх долга — переплата",
    ],
    "Операции к удалённым долгам": [
        "операция №5 (пользователь 700000001, 02.11.2026): «Дал в долг: Улугбек» — дал в долг 60 000 UZS — "
        "удалён долг №8",
    ],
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


def label_of(out: str) -> str:
    """Метка запуска из вывода --apply."""
    return re.search(r"--rollback (\S+)", out).group(1)


def section(out: str, title: str) -> Optional[list[str]]:
    """Пункты раздела отчёта — строки с отступом под заголовком, который начинается с title; раздела нет — None."""
    lines = out.splitlines()
    starts = [number for number, line in enumerate(lines) if line.startswith(title)]
    if not starts:
        return None
    items = []
    for line in lines[starts[0] + 1:]:
        if not line.startswith("  "):
            break
        items.append(line.strip())
    return items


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


@pytest.mark.anyio
async def test_dry_run_reports_everything_left_without_links(v090_db_url):
    """Защищает отчёт для владельца (раздел 3): несвязанное и почему — дважды записанный долг, возврат без выдачи;
    переплаты; коды валют не из списка; долги, где найденных возвратов больше или меньше paid_amount, и чем закрыта
    разница; операции к удалённым долгам; что остаётся без связей; вид 9."""
    out = await migrate.run(v090_db_url)

    for title, items in DRY_RUN_REPORT.items():
        assert section(out, title) == items, title
    lines = out.splitlines()
    assert ("Будет добавлено: связей выдачи (issue) — 13, возврата (repayment) — 10, «погашено раньше» (legacy) — 1; "
            "документов вида 5 — 4.") in lines
    assert ("Остаются без связей, как есть: удалённые долги — 1, удалённые операции долгов — 2, "
            "люди без долга (вид 4) — 1.") in lines
    assert "(вид 9)" in out


@pytest.mark.anyio
async def test_second_apply_changes_nothing_and_prints_same_report(v090_db_url, v090_engine):
    """Защищает повторный запуск: всё уже связанное пропускается — ни одной новой строки ни в одной таблице,
    а отчёт тот же, что у первого запуска."""
    first = await migrate.run(v090_db_url, apply=True)
    migrated = await database(v090_engine)

    second = await migrate.run(v090_db_url, apply=True)

    assert "Переносить нечего" in second
    assert await database(v090_engine) == migrated
    assert second.split("\nОтчёт\n")[1] == first.split("\nОтчёт\n")[1]


@pytest.mark.anyio
async def test_rollback_returns_every_row_to_before_apply(v090_db_url, v090_engine):
    """Защищает откат: по метке удаляются связи, документы вида 5 и журнал этого запуска — строки debts,
    transactions и debt_links снова как до --apply (таблицы, созданные --apply, остаются пустыми)."""
    before = {table: await rows(v090_engine, table) for table in ("debts", "transactions", "debt_links")}
    out = await migrate.run(v090_db_url, apply=True)

    await migrate.run(v090_db_url, rollback=label_of(out))

    assert {table: await rows(v090_engine, table) for table in before} == before
    assert await rows(v090_engine, "debt_migration_log") == []


@pytest.mark.anyio
async def test_failed_apply_leaves_nothing(v090_db_url, v090_engine, monkeypatch):
    """Защищает «одной транзакцией»: сбой посреди --apply — после документов и связей, до журнала — не оставляет
    ни строк, ни таблиц пилота."""
    async def broken(*args):
        raise RuntimeError("сбой посреди переноса")

    monkeypatch.setattr(migrate, "_states", broken)
    before = await database(v090_engine)

    with pytest.raises(RuntimeError):
        await migrate.run(v090_db_url, apply=True)

    assert await database(v090_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["новый возврат", "«Отменить» возврата"])
async def test_rollback_refuses_after_service_changed_migrated_records(v090_db_url, v090_engine, change):
    """Защищает то, что сделано после переноса: если сервис уже менял перенесённый долг или операцию — новый
    возврат, «Отменить», — откат отказывает понятным текстом и ничего не удаляет."""
    label = label_of(await migrate.run(v090_db_url, apply=True))
    async with AsyncSession(v090_engine) as session:
        if change == "новый возврат":
            await service.repay_debts(session, user_id=A, direction="they_owe", person_name="Дилшод",
                                      amount=D(50000), currency="UZS")
        else:
            [dilshod_return] = await fetch(v090_engine, """
                SELECT id FROM transactions WHERE person_name = 'Дилшод' AND source = 'debt_returned'""")
            await service.cancel_operation(session, user_id=A, transaction_id=dilshod_return.id)
    changed = await database(v090_engine)

    with pytest.raises(migrate.Refused, match="ничего не удалено: после переноса изменились долг №7"):
        await migrate.run(v090_db_url, rollback=label)

    assert await database(v090_engine) == changed


@pytest.mark.anyio
async def test_rollback_with_unknown_label_refuses(v090_db_url):
    """Защищает от отката «не того»: переноса в базе не было или метки нет в журнале — отказ."""
    with pytest.raises(migrate.Refused, match="перенос в этой базе не записывался"):
        await migrate.run(v090_db_url, rollback="20261217-000000-0000")
    await migrate.run(v090_db_url, apply=True)
    with pytest.raises(migrate.Refused, match="такого запуска --apply в журнале нет"):
        await migrate.run(v090_db_url, rollback="20261217-000000-0000")


def test_cli_prints_dry_run_and_exits_with_refusal_text(v090_db_url, monkeypatch, capsys):
    """Защищает запуск владельцем: без ключей — пробный прогон; отказ отката — понятный текст и код выхода не 0,
    без трассировки; --apply и --rollback вместе не принимаются."""
    monkeypatch.setattr(migrate, "settings", SimpleNamespace(database_url=v090_db_url))

    migrate.main([])
    assert "Пробный прогон" in capsys.readouterr().out
    with pytest.raises(SystemExit) as refused:
        migrate.main(["--rollback", "20261217-000000-0000"])
    assert "не найдена" in str(refused.value.code)
    with pytest.raises(SystemExit):
        migrate.main(["--apply", "--rollback", "20261217-000000-0000"])


@pytest.mark.anyio
async def test_service_repays_migrated_debts_after_apply(v090_db_url, v090_engine):
    """Защищает переход на сервис этапа 1а: если новая версия запущена до переноса, возврат на старый долг
    отказывает («пока нельзя изменить»); после --apply возврат части проходит на долги видов 1–3, 5–7 и на старый
    долг с кодом валюты не из списка — в его валюте (вопрос 41); остатки уменьшаются на его сумму, база верна
    по разделу 3."""
    async with v090_engine.begin() as conn:  # старт новой версии создаёт таблицу связей
        await conn.run_sync(Base.metadata.create_all, tables=[DebtLink.__table__])
    async with AsyncSession(v090_engine) as session:
        with pytest.raises(service.DebtServiceError, match="^Этот долг пока нельзя изменить"):
            await service.repay_debts(session, user_id=A, direction="they_owe", person_name="Сардор",
                                      amount=D(50000), currency="UZS")

    await migrate.run(v090_db_url, apply=True)

    async with AsyncSession(v090_engine) as session:
        for user_id, direction, name, amount, currency in REPAYMENTS:
            await service.repay_debts(session, user_id=user_id, direction=direction, person_name=name,
                                      amount=amount, currency=currency)
        totals = {user_id: await service.debt_totals(session, user_id=user_id) for user_id in EXPECTED_TOTALS}
    await assert_migrated(v090_engine)
    expected = {user_id: dict(user_totals) for user_id, user_totals in EXPECTED_TOTALS.items()}
    for user_id, direction, _, amount, currency in REPAYMENTS:
        expected[user_id][(direction, currency)] -= amount
    assert totals == expected


@pytest.mark.anyio
async def test_people_and_history_after_apply_show_bot_operations_once(v090_db_url, v090_engine):
    """Защищает чтение для каналов на перенесённой базе: у «Сардор» видны выдача бота без person_name и возврат
    200 000 — каждая один раз, снятый возврат 50 000 и доход «Сардор вернул 40 000» (вид 9) не видны; у «Дилшод»
    операции и со связью, и с person_name — без повторов; записи второго пользователя не видны. Люди — из строк
    debts и операций долга с именем, человек без долга (вид 4) — с пустыми остатками, остатки — как debt_totals."""
    await migrate.run(v090_db_url, apply=True)

    async with AsyncSession(v090_engine) as session:
        sardor = await service.person_history(session, user_id=A, person_name="Сардор")
        dilshod = await service.person_history(session, user_id=A, person_name="Дилшод")
        people = {person.name: person for person in await service.list_people(session, user_id=A)}
        totals = {name: await service.debt_totals(session, user_id=A, person_name=name) for name in people}

    assert [(t.user_id, t.description, t.amount) for t in sardor] == [
        (A, "Вернул долг: Сардор", D(200000)), (A, "Дал в долг: Сардор", D(500000))]
    assert [(t.user_id, t.person_name, t.source, t.amount) for t in dilshod] == [
        (A, "Дилшод", "debt_returned", D(150000)), (A, "Дилшод", "debt_given", D(400000))]
    assert set(people) == {"Азиз", "Бекзод", "Дилшод", "Жасур", "Камола", "Нодира", "Ольга", "Сардор", "Тимур",
                           "Шахло"}
    assert {name: person.totals for name, person in people.items()} == totals
    assert (people["Камола"].totals, people["Камола"].debts) == ({}, ())
    assert people["Ольга"].nearest_due == {("i_owe", "USD"): datetime(2026, 12, 20)}


@pytest.mark.anyio
async def test_issue_edited_away_from_its_debt_does_not_double_it(v090_db_url, v090_engine):
    """Своя находка проверки. Защищает «ни один долг не удваивается» (раздел 3): у долга вида 6 выдачу потом
    правили (PUT /api/transactions, другая сумма), и к своей строке debts она не подходит. Без защиты скрипт
    сделал бы из неё документ вида 5 — второй долг того же человека, и остаток вырос бы вдвое. Теперь документа
    нет, а операция — в отчёте с причиной."""
    tx_type, category = V090_DEBT_OPERATIONS["debt_given"]
    at = V090_T0 + 9 * DAY
    async with v090_engine.begin() as conn:
        debt_id = await conn.scalar(Debt.__table__.insert().values(
            user_id=A, direction="they_owe", person_name="Фаррух", amount=D(120000), currency="UZS",
            description="телефон", created_at=at).returning(Debt.__table__.c.id))
        await conn.execute(Transaction.__table__.insert().values(
            user_id=A, type=tx_type, amount=D(100000), currency="UZS", category=category, source="debt_given",
            person_name="Фаррух", description="телефон", date=at, created_at=at + timedelta(seconds=1)))

    out = await migrate.run(v090_db_url, apply=True)

    assert await fetch(v090_engine, "SELECT id FROM debts WHERE person_name = 'Фаррух'") == [(debt_id,)]
    async with AsyncSession(v090_engine) as session:
        totals = await service.debt_totals(session, user_id=A)
    assert totals[("they_owe", "UZS")] == EXPECTED_TOTALS[A][("they_owe", "UZS")] + D(120000)
    assert f"у человека есть долг №{debt_id} без найденной выдачи — документ не создан, чтобы не удвоить долг" in out


@pytest.mark.anyio
async def test_deleted_person_record_does_not_take_mini_app_returns(v090_db_url, v090_engine):
    """Находка независимой проверки, «высокая». Защищает «возвраты человека — по документам вида 5» (раздел 3):
    в v0.9.0 «удалить человека» (DELETE /api/debts/persons/{имя}) скрывает его запись вида 4 — «мне должны»,
    сумма 0, UZS, — а «Новый человек» потом создаёт её снова. Скрытая запись ничего не гасила, но подходила
    к возвратам Бекзода по имени, направлению и валюте: они уходили в «операции к удалённым долгам», а его
    документы вида 5 оставались непогашенными — остаток вырос бы на 450 000."""
    async with v090_engine.begin() as conn:
        await conn.execute(Debt.__table__.insert().values(
            user_id=A, direction="they_owe", person_name="Бекзод", amount=D(0), currency="UZS", status="closed",
            is_active=False, created_at=V090_T0))

    out = await migrate.run(v090_db_url, apply=True)

    assert await links(v090_engine) == EXPECTED_LINKS
    async with AsyncSession(v090_engine) as session:
        assert await service.debt_totals(session, user_id=A) == EXPECTED_TOTALS[A]
    assert section(out, "Операции к удалённым долгам") == DRY_RUN_REPORT["Операции к удалённым долгам"]


@pytest.mark.anyio
async def test_bot_return_is_not_linked_to_debt_closed_through_api(v090_db_url, v090_engine):
    """Находка независимой проверки, «средняя». Защищает «связь — только однозначно» (раздел 3): у Ферузы два
    долга через POST /api/debts/ (вид 6); новый закрыт целиком через /pay (вид 7), потом бот («📥 Приход»)
    погасил часть старого — новый был уже закрыт. Скрипт отдавал возврат бота самому новому долгу, где
    paid_amount ещё не покрыт связями, — закрытому через /pay, и «Отменить» этого возврата потом изменил бы
    не тот долг. Теперь такой возврат неоднозначен и назван в отчёте, а paid_amount покрыт связью legacy."""
    at, hour, second = V090_T0 + 10 * DAY, timedelta(hours=1), timedelta(seconds=1)
    given, returned = V090_DEBT_OPERATIONS["debt_given"], V090_DEBT_OPERATIONS["debt_returned"]
    async with v090_engine.begin() as conn:
        for amount, paid, status, created in ((D(100000), D(30000), "partial", at),
                                              (D(50000), D(50000), "closed", at + hour)):
            await conn.execute(Debt.__table__.insert().values(
                user_id=A, direction="they_owe", person_name="Феруза", amount=amount, paid_amount=paid,
                currency="UZS", status=status, created_at=created))
            await conn.execute(Transaction.__table__.insert().values(
                user_id=A, type=given[0], amount=amount, currency="UZS", category=given[1], source="debt_given",
                person_name="Феруза", date=created, created_at=created + second))
        await conn.execute(Transaction.__table__.insert().values(  # /pay закрыл новый долг
            user_id=A, type=returned[0], amount=D(50000), currency="UZS", category=returned[1],
            source="debt_returned", person_name="Феруза", date=at + 2 * hour, created_at=at + 2 * hour))
        await conn.execute(Transaction.__table__.insert().values(  # бот: новый уже закрыт — гасит старый
            user_id=A, type=returned[0], amount=D(30000), currency="UZS", category=returned[1],
            source="debt_returned", description="Вернул долг: Феруза", date=at + 3 * hour, created_at=at + 3 * hour))

    out = await migrate.run(v090_db_url, apply=True)

    repaid = {(row[2], row[3]) for row in await links(v090_engine) if row[1] == "Феруза" and row[5] == "repayment"}
    assert (D(50000), "Вернул долг: Феруза") not in repaid  # возврат бота — к долгу, закрытому через /pay
    assert (D(100000), "Феруза") not in repaid  # /pay — к старому долгу
    await assert_migrated(v090_engine)
    assert "«Вернул долг: Феруза» — мне вернули 30 000 UZS — неоднозначно" in out


@pytest.mark.anyio
async def test_rollback_after_two_applies_undoes_only_its_own_run(v090_db_url, v090_engine):
    """Находка независимой проверки, «средняя»: пробела в тестах. Защищает откат по метке, когда запусков два:
    после первого --apply старая версия ещё писала — бот записал возврат на перенесённый долг Сардора, — и второй
    --apply связал его. Откат первой метки отказывает и ничего не удаляет: её долг уже менялся; откат второй
    удаляет только связь второго запуска и его журнал, связи и журнал первого остаются."""
    first = label_of(await migrate.run(v090_db_url, apply=True))
    first_links = await rows(v090_engine, "debt_links")
    tx_type, category = V090_DEBT_OPERATIONS["debt_returned"]
    at = V090_T0 + 10 * DAY
    async with v090_engine.begin() as conn:  # «📥 Приход» v0.9.0: paid_amount долга растёт, операция без person_name
        await conn.execute(text("UPDATE debts SET paid_amount = paid_amount + 50000 WHERE id = 1"))
        await conn.execute(Transaction.__table__.insert().values(
            user_id=A, type=tx_type, amount=D(50000), currency="UZS", category=category, source="debt_returned",
            description="Вернул долг: Сардор", date=at, created_at=at))
    second = label_of(await migrate.run(v090_db_url, apply=True))
    after_second = await database(v090_engine)

    with pytest.raises(migrate.Refused, match="ничего не удалено: после переноса изменились долг №1"):
        await migrate.run(v090_db_url, rollback=first)
    assert await database(v090_engine) == after_second

    await migrate.run(v090_db_url, rollback=second)
    assert await rows(v090_engine, "debt_links") == first_links
    with pytest.raises(migrate.Refused, match="изменились долг №1"):
        await migrate.run(v090_db_url, rollback=first)
