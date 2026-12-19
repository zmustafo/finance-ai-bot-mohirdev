"""PUT и DELETE /api/transactions/{id} (api/routers/transactions.py): операцию, связанную с долгом, правит и удаляет
сервис долгов core/services/debts.py (F19), обычную — прежний путь. Приложение API в процессе на тестовой базе."""
from decimal import Decimal

import pytest

from api import main as api_main
from api.deps import get_owner_id
from test_api_debts import DEBTS, add_tx, client, links, ok  # noqa: F401 — client — фикстура
from test_debt_service import USER, assert_one_truth, database, fetch

SAME = "Тип и валюту операции, связанной с долгом, не меняют — удалите её и запишите заново"


async def put(client, tx_id: int, **body):
    return await client.put(f"/api/transactions/{tx_id}", json=body)


async def not_found(response) -> bool:
    """404 договора API (раздел 2): detail — строка «Долг не найден» и у снятой, и у чужой, и у операции без связей."""
    return (response.status_code, response.json()) == (404, {"detail": "Долг не найден"})


async def given_and_returned(client, person_name: str = "Сардор") -> dict[str, int]:
    """Человек должен мне 100 000 сум и вернул 30 000: номера операций выдачи и возврата."""
    issued = await ok(await add_tx(client, "give", 100_000, person_name=person_name))
    returned = await ok(await add_tx(client, "receive_return", 30_000, person_name=person_name))
    return {"issue": issued["id"], "return": returned["id"]}


async def add_expense(client, amount=5000) -> dict:
    """Обычный расход без связи с долгом — как его пишет экран."""
    return await ok(await client.post("/api/transactions/", json={"type": "expense", "amount": amount,
                                                                  "category": "Еда"}))


@pytest.mark.anyio
async def test_edit_return_amount_reallocates_debt(client, fresh_engine):
    """Защищает: правка суммы возврата 30 000 → 50 000 — 200, связь и долг пересчитаны, долги сходятся
    с операциями."""
    ops = await given_and_returned(client)
    [(debt_id, *_)] = await fetch(fresh_engine, DEBTS)

    edited = await ok(await put(client, ops["return"], amount=50_000))

    assert (edited["id"], edited["amount"]) == (ops["return"], 50000.0)
    assert await links(fresh_engine, ops["return"]) == [(debt_id, "repayment", Decimal("50000.00"))]
    assert [row[3:7] for row in await fetch(fresh_engine, DEBTS)] == [
        (Decimal("100000.00"), Decimal("50000.00"), "UZS", "partial")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_edit_issue_amount_changes_debt(client, fresh_engine):
    """Защищает: новая сумма выдачи — новая сумма долга и связи issue."""
    ops = await given_and_returned(client)

    await ok(await put(client, ops["issue"], amount=120_000))

    assert [row[3:7] for row in await fetch(fresh_engine, DEBTS)] == [
        (Decimal("120000.00"), Decimal("30000.00"), "UZS", "partial")]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
@pytest.mark.parametrize("operation, body, text", [
    ("issue", {"amount": 20_000}, "Сумма выдачи меньше погашенного: погашено 30000.00 UZS"),
    ("issue", {"currency": "USD"}, SAME),
    ("return", {"type": "expense"}, SAME),
    ("return", {"amount": 100_001}, "Возврат больше остатка: осталось 100000.00 UZS"),
], ids=["выдача ниже погашенного", "валюта", "тип", "возврат больше долга"])
async def test_refused_edit_of_linked_operation_is_409_and_nothing_changes(client, fresh_engine, operation, body,
                                                                          text):
    """Защищает: правка, которую сервис не принимает, — 409 с его текстом, в базе ничего не меняется."""
    ops = await given_and_returned(client)
    before = await database(fresh_engine)

    response = await put(client, ops[operation], **body)

    assert (response.status_code, response.json()["detail"]) == (409, text), response.text
    assert await database(fresh_engine) == before


@pytest.mark.anyio
async def test_edit_date_and_text_of_linked_operation_skips_null_fields(client, fresh_engine):
    """Защищает: дата, описание и категория операции со связью правятся через сервис; дата из тела — начало дня;
    type, currency, amount и date со значением null не передаются — не 409 и не 500."""
    ops = await given_and_returned(client)
    links_before = await links(fresh_engine, ops["return"])

    edited = await ok(await put(client, ops["return"], date="2026-12-01", description="наличными",
                                category="Возврат", type=None, currency=None, amount=None))
    again = await ok(await put(client, ops["return"], date=None))

    assert {key: edited[key] for key in ("type", "amount", "currency", "category", "description", "date")} == {
        "type": "income", "amount": 30000.0, "currency": "UZS", "category": "Возврат",
        "description": "наличными", "date": "2026-12-01T00:00:00"}
    assert again == edited
    assert await links(fresh_engine, ops["return"]) == links_before
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_delete_of_linked_operations(client, fresh_engine):
    """Защищает: удаление возврата — долг снова active; удаление выдачи с возвратом — 409, база та же; выдачи без
    возвратов — долг и выдача скрыты."""
    ops = await given_and_returned(client)

    assert await ok(await client.delete(f"/api/transactions/{ops['return']}")) == {"deleted": True}
    assert [row[4:7] for row in await fetch(fresh_engine, DEBTS)] == [(Decimal("0.00"), "UZS", "active")]
    await assert_one_truth(fresh_engine)

    repaid = await given_and_returned(client, "Камола")
    before = await database(fresh_engine)
    response = await client.delete(f"/api/transactions/{repaid['issue']}")
    assert (response.status_code, "сначала удалите возвраты" in response.json()["detail"]) == (409, True)
    assert await database(fresh_engine) == before

    assert await ok(await client.delete(f"/api/transactions/{ops['issue']}")) == {"deleted": True}
    assert [row[0] for row in await fetch(fresh_engine, DEBTS) if not row[7]] == [
        (await fetch(fresh_engine, f"SELECT debt_id FROM debt_links WHERE transaction_id = {ops['issue']}"))[0][0]]
    assert await fetch(fresh_engine, f"SELECT is_active FROM transactions WHERE id = {ops['issue']}") == [(False,)]
    await assert_one_truth(fresh_engine)


@pytest.mark.anyio
async def test_plain_operation_is_edited_and_deleted_as_before(client, fresh_engine):
    """Защищает: операция без связей правится прежним путём — и описание null очищает; удаление — как раньше;
    снятая — 404 «Долг не найден» у PUT и {"deleted": false} у DELETE."""
    expense = await add_expense(client)

    edited = await ok(await put(client, expense["id"], amount=7000.5, category="Кафе", description="обед",
                                date="2026-12-03"))
    cleared = await ok(await put(client, expense["id"], description=None, type=None, date=None))

    assert {key: edited[key] for key in ("type", "amount", "currency", "category", "description", "date")} == {
        "type": "expense", "amount": 7000.5, "currency": "UZS", "category": "Кафе", "description": "обед",
        "date": "2026-12-03T00:00:00"}
    assert cleared == {**edited, "description": None}
    assert await ok(await client.delete(f"/api/transactions/{expense['id']}")) == {"deleted": True}
    assert await ok(await client.delete(f"/api/transactions/{expense['id']}")) == {"deleted": False}
    assert await not_found(await put(client, expense["id"], description="снова"))


@pytest.mark.anyio
async def test_amount_is_decimal_with_two_places(client, fresh_engine):
    """Защищает: сумма правки — Decimal до двух знаков, как у долгов: третий знак — 422, копейки не теряются."""
    expense = await add_expense(client)

    assert (await put(client, expense["id"], amount=12.505)).status_code == 422
    await ok(await put(client, expense["id"], amount=1234567.12))

    assert await fetch(fresh_engine, "SELECT amount FROM transactions") == [(Decimal("1234567.12"),)]


@pytest.mark.anyio
async def test_foreign_missing_or_removed_operation(client, fresh_engine):
    """Защищает: чужая или несуществующая операция — 404 у PUT и {"deleted": false} у DELETE, и со связью
    с долгом, и без; снятый возврат — 404 у PUT; в базе ничего не меняется."""
    ops = await given_and_returned(client)
    expense = await add_expense(client)
    before = await database(fresh_engine)

    api_main.app.dependency_overrides[get_owner_id] = lambda: USER + 1
    for tx_id in (ops["return"], ops["issue"], expense["id"], 999999):
        assert await not_found(await put(client, tx_id, description="чужое"))
        assert await ok(await client.delete(f"/api/transactions/{tx_id}")) == {"deleted": False}
    assert await database(fresh_engine) == before

    api_main.app.dependency_overrides[get_owner_id] = lambda: USER
    await ok(await client.delete(f"/api/transactions/{ops['return']}"))
    assert await not_found(await put(client, ops["return"], amount=10_000))
