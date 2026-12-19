"""Главная (GET /api/dashboard/) и ИИ-чат (build_financial_context) берут долги из сервиса долгов: итоги по
каждой валюте отдельно, валюты не складываются (шаг 11 плана, серверная часть). Пользователь — SCENARIO_USER
фикстуры api из tests/conftest.py."""
import pytest

from core.ai.financial_context import build_financial_context
from core.services.debts import debt_totals
from conftest import SCENARIO_USER

THEY_OWE = {"UZS": 150_000, "USD": 100, "RUB": 3_000}
I_OWE = {"UZS": 70_000, "USD": 12.5, "RUB": 500}


async def ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def add_tx(api, action: str, person: str, amount, currency: str = "UZS") -> dict:
    return await ok(await api.post("/api/debts/add_tx", json={
        "person_name": person, "action": action, "amount": amount, "currency": currency}))


async def add_debts(api) -> None:
    """Долги в UZS, USD и RUB в обе стороны: у Азиза часть возвращена, долг Сардора закрыт."""
    await add_tx(api, "give", "Азиз", 200_000)
    await add_tx(api, "receive_return", "Азиз", 50_000)
    await add_tx(api, "give", "Сардор", 80_000)
    await add_tx(api, "receive_return", "Сардор", 80_000)
    await add_tx(api, "give", "Дилшод", 100, "USD")
    await add_tx(api, "give", "Лола", 3_000, "RUB")
    await add_tx(api, "take", "Бобур", 70_000)
    await add_tx(api, "take", "Камола", 12.5, "USD")
    await add_tx(api, "take", "Жасур", 500, "RUB")


def persons_totals(people: list[dict]) -> dict:
    """Итоги вкладки «Долги»: остатки людей, сложенные по направлению и валюте."""
    result: dict[str, dict] = {"they_owe": {}, "i_owe": {}}
    for person in people:
        for direction in result:
            for currency, amount in person[direction].items():
                result[direction][currency] = result[direction].get(currency, 0) + amount
    return result


@pytest.mark.anyio
async def test_dashboard_debts_by_currency_equals_service_and_debts_tab(api, scenario_sessions):
    """Защищает: блок долгов главной — из debt_totals, по валютам отдельно; совпадает с вкладкой «Долги»;
    12.5 USD не округляется; закрытый долг не попадает; they_owe_me и i_owe — только остаток в UZS."""
    await add_debts(api)

    debts = (await ok(await api.get("/api/dashboard/")))["debts"]

    assert debts["by_currency"] == {"they_owe": THEY_OWE, "i_owe": I_OWE}
    async with scenario_sessions() as session:
        service = await debt_totals(session, user_id=SCENARIO_USER)
    assert debts["by_currency"] == {
        direction: {currency: float(total) for (d, currency), total in service.items() if d == direction}
        for direction in ("they_owe", "i_owe")}
    assert debts["by_currency"] == persons_totals(await ok(await api.get("/api/debts/persons")))
    assert (debts["they_owe_me"], debts["i_owe"]) == (150_000, 70_000)


@pytest.mark.anyio
async def test_dashboard_without_debts_has_zero_uzs_and_empty_currencies(api):
    """Защищает: без долгов — нули в UZS и пустые словари валют; долг только в USD не попадает в they_owe_me."""
    empty = (await ok(await api.get("/api/dashboard/")))["debts"]
    await add_tx(api, "give", "Дилшод", 100, "USD")
    usd_only = (await ok(await api.get("/api/dashboard/")))["debts"]

    assert empty == {"they_owe_me": 0, "i_owe": 0, "by_currency": {"they_owe": {}, "i_owe": {}}}
    assert usd_only == {"they_owe_me": 0, "i_owe": 0, "by_currency": {"they_owe": {"USD": 100}, "i_owe": {}}}


@pytest.mark.anyio
async def test_financial_context_debts_and_month_by_currency(api, scenario_sessions):
    """Защищает: ИИ-чат видит долги строкой на направление и валюту, без сумм, сложенных из разных валют;
    доход и расход месяца — без операций по долгам (выдачи 280 000, возвраты) и снятой операции 999,
    по валютам отдельно; строки людей — остаток каждого открытого долга в его валюте, закрытого долга нет:
    строки сравниваются целиком."""
    await add_debts(api)
    await ok(await api.post("/api/transactions/", json={"type": "income", "amount": 1_000_000, "category": "Зарплата"}))
    await ok(await api.post("/api/transactions/", json={"type": "expense", "amount": 300_000, "category": "Еда"}))
    await ok(await api.post("/api/transactions/", json={"type": "expense", "amount": 20, "currency": "USD",
                                                        "category": "Подписки"}))
    removed = await ok(await api.post("/api/transactions/", json={"type": "expense", "amount": 999,
                                                                  "category": "Еда"}))
    await ok(await api.delete(f"/api/transactions/{removed['id']}"))

    async with scenario_sessions() as session:
        text = await build_financial_context(SCENARIO_USER, session)
    lines = {line.strip() for line in text.splitlines()}

    for line in ("Мне должны: 150,000 UZS", "Мне должны: 100 USD", "Мне должны: 3,000 RUB",
                 "Я должен: 70,000 UZS", "Я должен: 12.5 USD", "Я должен: 500 RUB",
                 "Доходы: 1,000,000 UZS", "Расходы: 300,000 UZS", "Расходы: 20 USD",
                 "Баланс: +700,000 UZS", "Баланс: -20 USD",
                 "Мне должны — люди:", "• Азиз: 150,000 UZS", "• Дилшод: 100 USD", "• Лола: 3,000 RUB",
                 "Я должен — люди:", "• Бобур: 70,000 UZS", "• Камола: 12.5 USD", "• Жасур: 500 RUB"):
        assert line in lines, f"нет строки «{line}»:\n{text}"
    assert "Сардор" not in text, text  # его долг закрыт
    for mixed in ("153,100", "70,512", "всего"):  # суммы из разных валют и прежнее «всего … UZS»
        assert mixed not in text, f"«{mixed}» в тексте:\n{text}"


@pytest.mark.anyio
@pytest.mark.parametrize("month", [0, 13, -1])
async def test_dashboard_month_outside_1_12_is_422(api, month):
    """Защищает: месяц вне 1–12 — 422 со списком ошибок, а не 500 при подсчёте месяца."""
    response = await api.get("/api/dashboard/", params={"month": month})

    assert response.status_code == 422, response.text
    assert [error["loc"] for error in response.json()["detail"]] == [["query", "month"]]


@pytest.mark.anyio
@pytest.mark.parametrize("year", [0, -1, 9999, 10000])
async def test_dashboard_year_outside_1_9998_is_422(api, year):
    """Защищает: год вне 1–9998 — 422, а не 500 при подсчёте месяца (декабрь берёт год+1) и не тихая подмена года 0 текущим."""
    response = await api.get("/api/dashboard/", params={"year": year, "month": 12})

    assert response.status_code == 422, response.text
    assert [error["loc"] for error in response.json()["detail"]] == [["query", "year"]]


@pytest.mark.anyio
@pytest.mark.parametrize(("year", "month"), [(1, 1), (9998, 12)])
async def test_dashboard_year_edges_are_accepted(api, year, month):
    """Защищает: крайние допустимые год и месяц дают 200 и возвращаются как есть."""
    response = await api.get("/api/dashboard/", params={"year": year, "month": month})

    assert response.status_code == 200, response.text
    assert response.json()["month"] == {"year": year, "month": month}
