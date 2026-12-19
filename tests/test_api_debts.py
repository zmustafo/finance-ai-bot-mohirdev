"""Маршруты долгов (api/routers/debts.py) пишут и читают только через сервис core/services/debts.py: приложение API
в процессе на тестовой базе, правило «одной правды» — assert_one_truth из tests/test_debt_service.py."""
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from api import main as api_main
from api.deps import get_owner_id
from api.routers import reports
from core.excel.generator import build_debt_report
from core.services import debts as service
from db.models import Debt, DebtLink, Transaction
from test_debt_service import USER, add_old_debt, assert_one_truth, database, fetch, statements

DEBTS = "SELECT id, direction, person_name, amount, paid_amount, currency, status, is_active FROM debts ORDER BY id"
# 404 по договору API (раздел 2): одна строка на «нет долга», «чужой» и «уже снят»
CONTRACT_404 = (404, {"detail": "Долг не найден"})


@pytest.fixture
async def client(api):
    """Клиент API от имени USER из tests/test_debt_service.py: его старые долги пишет add_old_debt."""
    api_main.app.dependency_overrides[get_owner_id] = lambda: USER
    return api


def answer(response) -> tuple:
    return response.status_code, response.json()


async def ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def add_tx(client, action: str, amount, currency: str = "UZS", person_name: str = "Сардор", **extra):
    return await client.post("/api/debts/add_tx", json={"person_name": person_name, "action": action,
                                                        "amount": amount, "currency": currency, **extra})


async def create(client, amount, direction: str = "they_owe", **extra) -> dict:
    return await ok(await client.post("/api/debts/", json={"direction": direction, "person_name": "Сардор",
                                                          "amount": amount, **extra}))


async def links(engine, tx_id: int) -> list:
    return await fetch(engine, f"SELECT debt_id, role, amount FROM debt_links WHERE transaction_id = {tx_id} "
                               f"ORDER BY debt_id")


@pytest.mark.anyio
@pytest.mark.parametrize("issue, repay, direction", [("give", "receive_return", "they_owe"),
                                                     ("take", "my_return", "i_owe")])
async def test_add_tx_issue_and_return_go_through_service(client, fresh_engine, issue, repay, direction):
    """Защищает: выдача add_tx — долг, операция и связь issue; возврат — операция и связь repayment с долгом;
    имя обрезается по краям."""
    issued = await ok(await add_tx(client, issue, 100_000, person_name="  Сардор "))
    [(debt_id, *_)] = await fetch(fresh_engine, DEBTS)
    assert await links(fresh_engine, issued["id"]) == [(debt_id, "issue", Decimal("100000.00"))]
    await assert_one_truth(fresh_engine)

    returned = await ok(await add_tx(client, repay, 30_000))

    assert await links(fresh_engine, returned["id"]) == [(debt_id, "repayment", Decimal("30000.00"))]
    assert await fetch(fresh_engine, DEBTS) == [
        (debt_id, direction, "Сардор", Decimal("100000.00"), Decimal("30000.00"), "UZS", "partial", True)]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_add_tx_date_is_kept(client, fresh_engine):
    """Защищает: дата из запроса не теряется молча — у операции выдачи и возврата та дата, что прислали; дата
    пишется сервисом вместе с операцией, без второй записи (UPDATE) операции."""
    with statements(fresh_engine) as sent:
        issued = await ok(await add_tx(client, "give", 1000, date="2026-12-01T10:30:00"))
        returned = await ok(await add_tx(client, "receive_return", 400, date="2026-12-02T09:00:00"))

    assert await fetch(fresh_engine, f"SELECT id, date::text FROM transactions ORDER BY id") == [
        (issued["id"], "2026-12-01 10:30:00"), (returned["id"], "2026-12-02 09:00:00")]
    assert [sql for sql in sent if sql.lstrip().upper().startswith("UPDATE TRANSACTIONS")] == []
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("body", [
    {"action": "give", "currency": "EUR"},  # выдача — только в валюте из списка
    {"action": "lend"},  # действие не из списка
    {"action": "give", "amount": 1_000_000_001},  # больше предела
    {"action": "give", "amount": 12.505},  # третий знак
    {"action": "give", "amount": 0},
    {"action": "receive_return", "currency": "EURO"},  # код валюты возврата — до 3 знаков
    {"action": "give", "date": "вчера"},
])
async def test_add_tx_bad_input_is_422_with_list_and_nothing_changes(client, fresh_engine, body):
    """Защищает: неверный ввод — 422 со списком ошибок (type, loc, msg), а не 500 (договор API, открытое место 8)."""
    response = await client.post("/api/debts/add_tx", json={"person_name": "Сардор", "amount": 1000,
                                                            "currency": "UZS", **body})

    assert response.status_code == 422, response.text
    assert all({"type", "loc", "msg"} <= set(error) for error in response.json()["detail"])
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


@pytest.mark.anyio
async def test_amount_with_cents_is_kept(client, fresh_engine):
    """Защищает: 12.50 USD хранится как 12.50 — без float на пути в базу."""
    await ok(await add_tx(client, "take", 12.50, "USD"))

    assert await fetch(fresh_engine, "SELECT amount, currency FROM debts") == [(Decimal("12.50"), "USD")]
    assert await fetch(fresh_engine, "SELECT amount FROM transactions") == [(Decimal("12.50"),)]


@pytest.mark.anyio
async def test_return_of_old_eur_debt(client, scenario_sessions, fresh_engine):
    """Защищает: старый долг в валюте не из списка можно вернуть (договор API, раздел «Долги»)."""
    await add_old_debt(scenario_sessions, "EUR", Decimal("500"))

    await ok(await add_tx(client, "receive_return", 200, "EUR"))

    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("person_name, amount, text", [("Сардор", 100_001, "Возврат больше остатка"),
                                                       ("Камола", 1, "Возвращать нечего")])
async def test_return_above_remainder_or_without_debt_is_409_and_nothing_changes(client, fresh_engine,
                                                                                 person_name, amount, text):
    """Защищает: возврат больше остатка и без долга — 409 с текстом сервиса, в базе ничего не меняется."""
    await ok(await add_tx(client, "give", 100_000))
    before = await database(fresh_engine)

    response = await add_tx(client, "receive_return", amount, person_name=person_name)

    assert (response.status_code, text in response.json()["detail"]) == (409, True), response.text
    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_return_in_uzs_of_usd_only_debt_is_409(client, fresh_engine):
    """Защищает: возврат в сумах по долгу только в долларах (так шлёт нынешний экран) — 409, не доход."""
    await ok(await add_tx(client, "give", 100, "USD"))
    before = await database(fresh_engine)

    response = await add_tx(client, "receive_return", 50, "UZS")

    assert response.status_code == 409, response.text
    assert "UZS" in response.json()["detail"]
    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("person_name, currency, text", [
    ("Сардор", "UZS", "Возвращать нечего: вам не должны в UZS"),
    ("Сардор", "RUB", "Возвращать нечего: вам не должны в RUB"),
    ("Камола", "USD", "Возвращать нечего: вам не должны в USD"),
    ("Сардор", "GBP", "Валюта — одна из UZS, USD, RUB"),
])
async def test_return_in_currency_without_debt_is_409_with_service_text(client, fresh_engine, person_name, currency,
                                                                        text):
    """Защищает: возврат в валюте, где у человека нет долга, — 409 с текстом сервиса: по коду из списка —
    «Возвращать нечего», по коду не из списка — список валют; в базе ничего не меняется."""
    await ok(await add_tx(client, "give", 100, "USD"))
    before = await database(fresh_engine)

    response = await add_tx(client, "receive_return", 50, currency, person_name=person_name)

    assert (response.status_code, response.json()["detail"]) == (409, text), response.text
    assert await database(fresh_engine) == before


@pytest.mark.anyio
@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-Infinity"])
async def test_add_tx_not_a_number_amount_is_422(client, fresh_engine, amount):
    """Защищает: сумма NaN или бесконечность в теле — 422 со списком ошибок, а не 500 при записи ответа."""
    body = f'{{"person_name": "Сардор", "action": "give", "currency": "UZS", "amount": {amount}}}'

    response = await client.post("/api/debts/add_tx", content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422, response.text
    assert all({"type", "loc", "msg"} <= set(error) for error in response.json()["detail"])
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


@pytest.mark.anyio
async def test_create_debt_keeps_due_date_and_bad_date_is_422(client, fresh_engine):
    """Защищает: POST /api/debts/ — долг через сервис со сроком; неверная дата — 422, не 400."""
    debt = await create(client, 50_000, due_date="2026-12-30", description="на ремонт")

    assert (debt["due_date"], debt["amount"], debt["status"]) == ("2026-12-30T00:00:00", 50000.0, "active")
    assert len(await links(fresh_engine, (await fetch(fresh_engine, "SELECT id FROM transactions"))[0][0])) == 1
    await assert_one_truth(fresh_engine)
    response = await client.post("/api/debts/", json={"direction": "they_owe", "person_name": "Сардор",
                                                      "amount": 1, "due_date": "30.12.2026"})
    assert response.status_code == 422, response.text


@pytest.mark.anyio
async def test_pay_with_amount_repays_oldest_and_without_amount_closes(client, fresh_engine):
    """Защищает: pay с суммой гасит самые старые долги человека в этой валюте и направлении; без суммы —
    закрывает этот долг; ответ — долг, перечитанный после записи."""
    older = await create(client, 100)
    newer = await create(client, 50)

    paid = await ok(await client.post(f"/api/debts/{newer['id']}/pay", json={"amount": 30}))

    assert (paid["id"], paid["paid_amount"], paid["status"]) == (newer["id"], 0.0, "active")
    assert [row[4] for row in await fetch(fresh_engine, DEBTS)] == [Decimal("30.00"), Decimal("0.00")]
    closed = await ok(await client.post(f"/api/debts/{newer['id']}/pay", json={}))
    assert (closed["paid_amount"], closed["status"]) == (50.0, "closed")
    await assert_one_truth(fresh_engine)
    assert older["id"] != newer["id"]


@pytest.mark.anyio
async def test_close_person_writes_one_operation_and_its_delete_restores_remainders(client, fresh_engine):
    """Защищает: «Закрыть» — одна операция со связью на каждый открытый долг пары; удаление этой операции
    через DELETE /api/transactions/{id} возвращает остатки, как до «Закрыть»."""
    first = await create(client, 100, currency="USD")
    second = await create(client, 50, currency="USD")
    await ok(await client.post(f"/api/debts/{first['id']}/pay", json={"amount": 40}))
    await create(client, 70)  # другая валюта — не тронута
    before = await fetch(fresh_engine, DEBTS)

    closed = await ok(await client.post("/api/debts/persons/Сардор/close",
                                        json={"direction": "they_owe", "currency": "USD"}))

    assert closed == {"id": closed["id"], "amount": 110.0, "currency": "USD"}
    assert await links(fresh_engine, closed["id"]) == [(first["id"], "repayment", Decimal("60.00")),
                                                       (second["id"], "repayment", Decimal("50.00"))]
    await assert_one_truth(fresh_engine)
    await ok(await client.delete(f"/api/transactions/{closed['id']}"))
    assert await fetch(fresh_engine, DEBTS) == before
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_delete_debt_and_person(client, fresh_engine):
    """Защищает: удаление долга без возвратов скрывает его и выдачу; с возвратом — 409; нет долга — 404 в pay
    и DELETE со строкой договора «Долг не найден»; человека с операциями не удалить — 409; пустого — можно."""
    empty = await create(client, 100)
    repaid = await create(client, 100, currency="USD")
    await ok(await client.post(f"/api/debts/{repaid['id']}/pay", json={"amount": 1}))
    await ok(await client.post("/api/debts/persons", json={"person_name": "Камола"}))
    before = await database(fresh_engine)

    assert (await client.delete(f"/api/debts/{repaid['id']}")).status_code == 409
    assert (await client.delete("/api/debts/persons/Сардор")).status_code == 409
    assert answer(await client.delete("/api/debts/999999")) == CONTRACT_404
    assert answer(await client.post("/api/debts/999999/pay", json={})) == CONTRACT_404
    assert answer(await client.post("/api/debts/999999/pay", json={"amount": 1})) == CONTRACT_404
    assert await database(fresh_engine) == before

    assert await ok(await client.delete(f"/api/debts/{empty['id']}")) == {"deleted": True}
    assert await ok(await client.delete("/api/debts/persons/Камола")) == {"deleted": True}
    assert answer(await client.delete(f"/api/debts/{empty['id']}")) == CONTRACT_404
    assert await fetch(fresh_engine, "SELECT is_active FROM transactions WHERE amount = 100 AND currency = 'UZS'") \
        == [(False,)]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_close_person_in_old_currency_reaches_service(client, fresh_engine):
    """Защищает: валюта «Закрыть» — код до 3 знаков, как у возврата (договор API, раздел 1): EUR доходит до сервиса
    (там отказ — 409, а не 422 маршрута); код длиннее — 422."""
    await ok(await add_tx(client, "give", 100))
    before = await database(fresh_engine)

    close = lambda currency: client.post("/api/debts/persons/Сардор/close",  # noqa: E731
                                         json={"direction": "they_owe", "currency": currency})

    assert (await close("EUR")).status_code == 409
    assert (await close("EURO")).status_code == 422
    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_close_person_of_old_eur_debt(client, scenario_sessions, fresh_engine):
    """Защищает: «Закрыть» старый долг в валюте не из списка (договор API, раздел «Долги»)."""
    await add_old_debt(scenario_sessions, "EUR", Decimal("500"))

    await ok(await client.post("/api/debts/persons/Сардор/close", json={"direction": "they_owe", "currency": "EUR"}))

    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_delete_of_removed_or_foreign_operation_is_deleted_false(client, fresh_engine):
    """Защищает: DELETE /api/transactions/{id} на «не найдено» и «уже снята» — 200 {"deleted": false} (договор
    API, 4.4), и для операции со связями с долгом; чужой номер отвечает так же, как несуществующий."""
    await ok(await add_tx(client, "give", 100_000))
    returned = await ok(await add_tx(client, "receive_return", 30_000))
    before = await database(fresh_engine)

    api_main.app.dependency_overrides[get_owner_id] = lambda: USER + 1
    assert await ok(await client.delete(f"/api/transactions/{returned['id']}")) == {"deleted": False}
    assert await ok(await client.delete("/api/transactions/999999")) == {"deleted": False}
    assert await database(fresh_engine) == before

    api_main.app.dependency_overrides[get_owner_id] = lambda: USER
    assert await ok(await client.delete(f"/api/transactions/{returned['id']}")) == {"deleted": True}
    assert await ok(await client.delete(f"/api/transactions/{returned['id']}")) == {"deleted": False}
    await assert_one_truth(fresh_engine)


# --- Чтение: список и карточка людей только через сервис (шаг 10 плана) ---------------------------------------

def remainders(totals: dict, direction: str) -> dict:
    """Остатки сервиса (debt_totals) в форме ответа API: валюта → число, только больше нуля."""
    return {currency: float(value) for (side, currency), value in totals.items() if side == direction and value > 0}


async def add_bot_debt(sessions, person_name: str, amount: Decimal, due_date=None) -> int:
    """Долг, выданный ботом: строка debts и операция выдачи без имени, связанная с долгом только связью issue."""
    async with sessions() as session:
        debt = Debt(user_id=USER, direction="they_owe", person_name=person_name, amount=amount, paid_amount=0,
                    currency="UZS", status="active", due_date=due_date)
        operation = Transaction(user_id=USER, type="expense", amount=amount, currency="UZS",
                                category="Долг выдан", source="debt_given", person_name=None)
        session.add_all([debt, operation])
        await session.flush()
        session.add(DebtLink(debt_id=debt.id, transaction_id=operation.id, role="issue", amount=amount))
        await session.commit()
        return operation.id


@pytest.mark.anyio
async def test_persons_list_remainders_equal_debt_totals_with_nearest_due(client, scenario_sessions, fresh_engine):
    """Защищает: остатки списка людей равны debt_totals сервиса, и для долга бота без имени в операции; старый
    код валюты (EUR) — своей строкой; 12.50 — без округления; due — ближайший срок пары; человек без операций —
    в конце списка, total_count — число операций истории, active_count — 1 при остатке."""
    await ok(await client.post("/api/debts/persons", json={"person_name": "Камола"}))
    await add_old_debt(scenario_sessions, "EUR", Decimal("500"))
    await create(client, 100, currency="USD", due_date="2026-12-30")
    await create(client, 40, currency="USD", due_date="2026-12-20")
    await create(client, 70)
    await ok(await add_tx(client, "take", 12.50, "USD"))
    await add_bot_debt(scenario_sessions, "Жасур", Decimal("300000"), datetime(2027, 1, 5))

    people = {person["person_name"]: person for person in await ok(await client.get("/api/debts/persons"))}

    async with scenario_sessions() as session:
        for name, person in people.items():
            totals = await service.debt_totals(session, user_id=USER, person_name=name)
            assert (person["they_owe"], person["i_owe"]) == (remainders(totals, "they_owe"),
                                                             remainders(totals, "i_owe")), name
    assert people["Сардор"]["they_owe"] == {"EUR": 500.0, "USD": 140.0, "UZS": 70.0}
    assert people["Сардор"]["i_owe"] == {"USD": 12.5}
    assert people["Сардор"]["due"] == {"they_owe": {"EUR": None, "USD": "2026-12-20T00:00:00", "UZS": None},
                                       "i_owe": {"USD": None}}
    assert people["Жасур"]["due"] == {"they_owe": {"UZS": "2027-01-05T00:00:00"}, "i_owe": {}}
    assert [(p["total_count"], p["active_count"]) for p in people.values()] == [(1, 1), (5, 1), (0, 0)]
    assert list(people) == ["Жасур", "Сардор", "Камола"]


@pytest.mark.anyio
async def test_person_card_shows_bot_debt_and_its_return_once(client, scenario_sessions, fresh_engine):
    """Защищает: в карточке человека долг бота (операция без имени, только связь) и его возврат — по одному
    разу, сначала новые; долги — в форме _fmt; остатки и срок — как в списке."""
    issue_id = await add_bot_debt(scenario_sessions, "Жасур", Decimal("300000"))
    returned = await ok(await add_tx(client, "receive_return", 100_000, person_name="Жасур"))

    card = await ok(await client.get("/api/debts/persons/Жасур"))

    assert [(t["id"], t["source"], t["amount"]) for t in card["transactions"]] == [
        (returned["id"], "debt_returned", 100000.0), (issue_id, "debt_given", 300000.0)]
    assert [(d["person_name"], d["amount"], d["paid_amount"], d["status"]) for d in card["debts"]] == [
        ("Жасур", 300000.0, 100000.0, "partial")]
    assert (card["they_owe"], card["i_owe"], card["due"]) == (
        {"UZS": 200000.0}, {}, {"they_owe": {"UZS": None}, "i_owe": {}})
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_person_report_sees_the_same_history_as_the_card(client, scenario_sessions, monkeypatch):
    """Защищает: файл отчёта по человеку (POST /api/reports/debts/{имя}) строится из той же истории, что карточка:
    долг бота (операция без имени, только связь) и его возврат — по разу, сначала новые; долги — те же.
    Генератор файла — прежний."""
    issue_id = await add_bot_debt(scenario_sessions, "Жасур", Decimal("300000"))
    returned = await ok(await add_tx(client, "receive_return", 100_000, person_name="Жасур"))
    built = {}

    def build(person_name, transactions, debts):
        built.update(transactions=[t.id for t in transactions], debts=sorted(d.id for d in debts))
        return build_debt_report(person_name, transactions, debts)

    monkeypatch.setattr(reports, "async_session_maker", scenario_sessions)
    monkeypatch.setattr(reports, "get_bot", lambda: SimpleNamespace(send_document=AsyncMock()))
    monkeypatch.setattr(reports, "build_debt_report", build)

    sent = await ok(await client.post("/api/reports/debts/Жасур"))
    card = await ok(await client.get("/api/debts/persons/Жасур"))

    assert sent["ok"] is True
    assert built == {"transactions": [t["id"] for t in card["transactions"]],
                     "debts": sorted(d["id"] for d in card["debts"])}
    assert built["transactions"] == [returned["id"], issue_id]


@pytest.mark.anyio
async def test_person_card_debts_newest_first_old_eur_and_cents(client, scenario_sessions, fresh_engine):
    """Защищает: долги карточки — новые сверху; старый долг EUR — 200 и своя строка; 12.50 — без округления."""
    await add_old_debt(scenario_sessions, "EUR", Decimal("500"))
    newer = await create(client, 12.50, currency="USD")

    card = await ok(await client.get("/api/debts/persons/Сардор"))

    assert [(d["id"], d["amount"], d["currency"]) for d in card["debts"]] == [
        (newer["id"], 12.5, "USD"), (card["debts"][1]["id"], 500.0, "EUR")]
    assert card["they_owe"] == {"EUR": 500.0, "USD": 12.5}
    assert len(card["transactions"]) == 2


@pytest.mark.anyio
async def test_unknown_person_card_is_empty_and_other_user_sees_nothing(client, scenario_sessions, fresh_engine):
    """Защищает: неизвестное имя — 200 с пустыми полями; второй пользователь не видит чужих людей ни в списке,
    ни в карточке."""
    empty = {"debts": [], "transactions": [], "they_owe": {}, "i_owe": {}, "due": {"they_owe": {}, "i_owe": {}}}
    assert await ok(await client.get("/api/debts/persons/Никто")) == {"person_name": "Никто", **empty}
    await ok(await add_tx(client, "give", 1000))
    await add_bot_debt(scenario_sessions, "Жасур", Decimal("300000"))

    api_main.app.dependency_overrides[get_owner_id] = lambda: USER + 1

    assert await ok(await client.get("/api/debts/persons")) == []
    for name in ("Сардор", "Жасур"):
        assert await ok(await client.get(f"/api/debts/persons/{name}")) == {"person_name": name, **empty}
