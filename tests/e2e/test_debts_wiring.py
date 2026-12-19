"""Проводка экрана «Долги» на настоящем API и базе (задание B6): по тесту на каждый путь экрана, после действия —
проверка базы запросом к API теста. Данные — демо-засев scripts/seed_demo.py (сервис долгов): Азиз +200 000 UZS
со сроком через 5 дней; Тимур +2 000 000 UZS (срок через 14 дней, вернул 500 000) и +100 USD; Нодира −50 USD
со сроком сегодня; Камола −2 000 RUB через 32 дня; Жасур — всё вернул. Элементы — по роли и доступному имени."""
import re

import pytest

expect = pytest.importorskip("playwright.sync_api", reason="нет пакета playwright").expect

SEEDED_TOTALS = {"they_owe": {"UZS": 1_700_000, "USD": 100}, "i_owe": {"USD": 50, "RUB": 2000}}
MONEY = re.compile(r"[+−-]\d[\d\s]*(?:,\d+)? [A-Z]{3}")


def _plain(text: str) -> str:
    """Неразрывные пробелы разрядов (ru-RU) — обычными, пробелы схлопнуты."""
    return " ".join(text.replace("\xa0", " ").replace(" ", " ").split())


def _amounts(text: str) -> list[str]:
    return MONEY.findall(_plain(text))


def _open(app) -> None:
    app.seed()
    app.open_app()
    app.open_debts_tab()


def _person(app, name: str) -> dict:
    return app.get(f"/api/debts/persons/{name}")


def _open_person(app, name: str) -> None:
    app.page.get_by_role("button", name=re.compile(rf"^{name}\s")).first.click()
    expect(app.page.get_by_role("heading", name=name, level=1)).to_be_visible()
    expect(app.page.get_by_role("heading", name="История операций")).to_be_visible()


def _section(page, title: str):
    """Раздел списка или карточки по заголовку: «Мне должны · 2», «История операций»."""
    return page.locator("section").filter(has=page.get_by_role("heading", name=re.compile(rf"^{title}")))


def _history(page) -> list[str]:
    return [_plain(text) for text in _section(page, "История операций").get_by_role("listitem").all_inner_texts()]


def test_list_on_seeded_data(mini_app):
    """Список на засеве: итоги по валютам отдельными строками — те же, что в базе; люди по разделам в порядке
    ближайшего срока; метки срока; человек без долгов — «Все закрыты»."""
    _open(mini_app)
    page = mini_app.page

    totals = page.get_by_role("region", name="Итого по валютам")
    expect(totals).to_contain_text("+1 700 000 UZS")
    assert _amounts(totals.inner_text()) == ["+1 700 000 UZS", "+100 USD", "−50 USD", "−2 000 RUB"]
    they = [_plain(t) for t in _section(page, "Мне должны").get_by_role("listitem").all_inner_texts()]
    me = [_plain(t) for t in _section(page, "Я должен").get_by_role("listitem").all_inner_texts()]
    zero = [_plain(t) for t in _section(page, "Без долгов").get_by_role("listitem").all_inner_texts()]
    assert [row.split()[1] for row in they] == ["Азиз", "Тимур"]
    assert "+200 000 UZS" in they[0] and "осталось 5 дней" in they[0]
    assert "+1 500 000 UZS" in they[1] and "+100 USD" in they[1] and "осталось 14 дней" in they[1]
    assert [row.split()[1] for row in me] == ["Нодира", "Камола"]
    assert "−50 USD" in me[0] and "срок сегодня" in me[0]
    assert "−2 000 RUB" in me[1] and "осталось 32 дня" in me[1]
    assert len(zero) == 1 and "Жасур" in zero[0] and "Все закрыты" in zero[0]

    assert mini_app.get("/api/dashboard/")["debts"]["by_currency"] == SEEDED_TOTALS
    names = {p["person_name"] for p in mini_app.get("/api/debts/persons")}
    assert names == {"Азиз", "Тимур", "Нодира", "Камола", "Жасур"}


def test_person_card(mini_app):
    """Карточка: остатки по парам из базы, срок, история по убыванию даты с подписями по source."""
    _open(mini_app)
    page = mini_app.page
    _open_person(mini_app, "Тимур")

    expect(page.get_by_role("button", name="Частичный возврат: остаток 1 500 000 UZS")).to_be_visible()
    expect(page.get_by_role("button", name="Частичный возврат: остаток 100 USD")).to_be_visible()
    expect(page.get_by_text("осталось 14 дней")).to_be_visible()
    history = _history(page)
    assert [(row.split(" ")[1:3], _amounts(row)) for row in history] == [
        (["Вернули", "долг"], ["+500 000 UZS"]), (["Дал", "в"], ["−100 USD"]), (["Дал", "в"], ["−2 000 000 UZS"])]
    assert "на ремонт" in history[2]

    person = _person(mini_app, "Тимур")
    assert person["they_owe"] == {"UZS": 1_500_000, "USD": 100} and person["i_owe"] == {}
    assert [tx["source"] for tx in person["transactions"]] == ["debt_returned", "debt_given", "debt_given"]
    assert len(person["debts"]) == 2


def test_new_debt_from_row_plus(mini_app):
    """«＋» в строке Азиза: имя уже стоит, сумма, «Сохранить» — в базе второй долг, на экране новый остаток и итог."""
    _open(mini_app)
    page = mini_app.page
    page.get_by_role("button", name="Новый долг: Азиз").click()
    sheet = page.get_by_role("dialog", name="Новый долг")
    expect(sheet.get_by_label("Имя человека")).to_have_value("Азиз")
    sheet.get_by_label("Сумма").fill("50000")
    sheet.get_by_role("button", name="✓ Сохранить").click()

    expect(sheet).to_be_hidden()
    expect(page.get_by_role("status").filter(has_text="Записано")).to_be_attached()
    expect(_section(page, "Мне должны").get_by_role("listitem").first).to_contain_text("+250 000 UZS")
    expect(page.get_by_role("region", name="Итого по валютам")).to_contain_text("+1 750 000 UZS")

    person = _person(mini_app, "Азиз")
    assert person["they_owe"] == {"UZS": 250_000}
    assert [d["amount"] for d in person["debts"]] == [50_000, 200_000]
    assert [tx["source"] for tx in person["transactions"]] == ["debt_given", "debt_given"]


def test_partial_return(mini_app):
    """«Частично» у Тимура в UZS: 500 000 — лист закрылся, остаток 1 000 000 и в базе, и на экране."""
    _open(mini_app)
    page = mini_app.page
    _open_person(mini_app, "Тимур")
    page.get_by_role("button", name="Частичный возврат: остаток 1 500 000 UZS").click()
    sheet = page.get_by_role("dialog", name="Мне вернули часть")
    sheet.get_by_label("Сумма").fill("500000")
    sheet.get_by_role("button", name="✓ Сохранить").click()

    expect(sheet).to_be_hidden()
    expect(page.get_by_role("button", name="Частичный возврат: остаток 1 000 000 UZS")).to_be_visible()
    person = _person(mini_app, "Тимур")
    assert person["they_owe"] == {"UZS": 1_000_000, "USD": 100}
    newest = person["transactions"][0]
    assert (newest["source"], newest["amount"], newest["currency"]) == ("debt_returned", 500_000, "UZS")


def test_partial_return_more_than_rest_refused(mini_app):
    """«Больше остатка»: экран не отправляет сумму больше остатка карточки; остаток ушёл с другого устройства —
    отказ сервера 409 тоже под полем. Лист не закрывается, в базе только возврат с другого устройства."""
    mini_app.expect_status(409)
    _open(mini_app)
    page = mini_app.page
    _open_person(mini_app, "Азиз")
    page.get_by_role("button", name="Частичный возврат: остаток 200 000 UZS").click()
    sheet = page.get_by_role("dialog", name="Мне вернули часть")
    amount = sheet.get_by_label("Сумма")
    amount.fill("300000")
    sheet.get_by_role("button", name="✓ Сохранить").click()

    expect(sheet.get_by_role("alert")).to_have_text("Больше остатка (200 000 UZS). Вернули всё — нажмите «Закрыть»")
    expect(amount).to_have_attribute("aria-invalid", "true")
    assert _person(mini_app, "Азиз")["they_owe"] == {"UZS": 200_000}

    status, _ = mini_app.api("POST", "/api/debts/add_tx", {"person_name": "Азиз", "action": "receive_return",
                                                           "amount": 150000, "currency": "UZS"})
    assert status == 200
    amount.fill("100000")
    sheet.get_by_role("button", name="✓ Сохранить").click()

    alert = sheet.get_by_role("alert")
    expect(alert).to_contain_text("Сервер не принял запись")
    expect(alert).to_contain_text("Возврат больше остатка: осталось 50000")
    expect(sheet).to_be_visible()
    person = _person(mini_app, "Азиз")
    assert person["they_owe"] == {"UZS": 50_000}
    assert [tx["source"] for tx in person["transactions"]] == ["debt_returned", "debt_given"]


def test_close_and_undo(mini_app):
    """«Закрыть» без вопроса: одна операция возврата на весь остаток — в базе 0; «Отменить» снимает её — снова
    200 000, операции возврата нет."""
    _open(mini_app)
    page = mini_app.page
    _open_person(mini_app, "Азиз")
    page.get_by_role("button", name="Закрыть: долг возвращён полностью, 200 000 UZS").click()

    expect(page.get_by_role("status").filter(has_text="Долг закрыт")).to_contain_text("Долг закрыт: 200 000 UZS")
    expect(page.get_by_text("Все закрыты")).to_be_visible()
    person = _person(mini_app, "Азиз")
    assert person["they_owe"] == {}
    assert [(tx["source"], tx["amount"]) for tx in person["transactions"]] == [
        ("debt_returned", 200_000), ("debt_given", 200_000)]

    page.get_by_role("button", name="Отменить").click()
    expect(page.get_by_role("button", name="Закрыть: долг возвращён полностью, 200 000 UZS")).to_be_visible()
    person = _person(mini_app, "Азиз")
    assert person["they_owe"] == {"UZS": 200_000}
    assert [tx["source"] for tx in person["transactions"]] == ["debt_given"]


def test_edit_operation(mini_app):
    """Правка возврата Тимура 500 000 → 700 000: сервис раскладывает заново, остаток 1 300 000 в базе и на экране."""
    _open(mini_app)
    page = mini_app.page
    _open_person(mini_app, "Тимур")
    page.get_by_role("button", name="Редактировать: Вернули долг, +500 000 UZS").click()
    sheet = page.get_by_role("dialog", name="Редактировать операцию")
    sheet.get_by_label("Сумма").fill("700000")
    sheet.get_by_role("button", name="✓ Сохранить").click()

    expect(sheet).to_be_hidden()
    expect(page.get_by_role("button", name="Частичный возврат: остаток 1 300 000 UZS")).to_be_visible()
    expect(page.get_by_role("button", name="Редактировать: Вернули долг, +700 000 UZS")).to_be_visible()
    person = _person(mini_app, "Тимур")
    assert person["they_owe"] == {"UZS": 1_300_000, "USD": 100}
    assert person["transactions"][0]["amount"] == 700_000


def test_delete_operation(mini_app):
    """Удаление возврата, затем выдачи: после каждого — остатки и история в базе и на экране."""
    _open(mini_app)
    page = mini_app.page
    page.on("dialog", lambda dialog: dialog.accept())
    _open_person(mini_app, "Тимур")

    page.get_by_role("button", name="Удалить: Вернули долг, +500 000 UZS").click()
    expect(page.get_by_role("button", name="Частичный возврат: остаток 2 000 000 UZS")).to_be_visible()
    person = _person(mini_app, "Тимур")
    assert person["they_owe"] == {"UZS": 2_000_000, "USD": 100}
    assert [tx["source"] for tx in person["transactions"]] == ["debt_given", "debt_given"]

    page.get_by_role("button", name="Удалить: Дал в долг, −2 000 000 UZS").click()
    expect(page.get_by_role("button", name=re.compile("остаток 2 000 000 UZS"))).to_have_count(0)
    expect(page.get_by_role("button", name="Частичный возврат: остаток 100 USD")).to_be_visible()
    person = _person(mini_app, "Тимур")
    assert person["they_owe"] == {"USD": 100}
    assert [(tx["source"], tx["currency"]) for tx in person["transactions"]] == [("debt_given", "USD")]


def test_delete_issue_with_returns_refused(mini_app):
    """Выдачу, по которой уже есть возврат, сервис не удаляет (409): текст словаря и текст сервиса внизу карточки,
    в базе ничего не изменилось."""
    mini_app.expect_status(409)
    _open(mini_app)
    page = mini_app.page
    page.on("dialog", lambda dialog: dialog.accept())
    _open_person(mini_app, "Тимур")

    page.get_by_role("button", name="Удалить: Дал в долг, −2 000 000 UZS").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("Сервер не дал удалить")
    expect(alert).to_contain_text("По долгу уже погашено 500000")
    person = _person(mini_app, "Тимур")
    assert person["they_owe"] == {"UZS": 1_500_000, "USD": 100}
    assert len(person["transactions"]) == 3
    assert len(_history(page)) == 3


def test_home_block_equals_tab_totals(mini_app):
    """Блок долгов на главной и итоги вкладки — одни и те же строки по валютам, и они равны итогам базы."""
    mini_app.seed()
    mini_app.open_app()
    page = mini_app.page
    they_home = page.locator('[data-debts="they_owe"]')
    expect(they_home).to_contain_text("+1 700 000 UZS")
    home = _amounts(they_home.inner_text()) + _amounts(page.locator('[data-debts="i_owe"]').inner_text())

    mini_app.open_debts_tab()
    tab = _amounts(page.get_by_role("region", name="Итого по валютам").inner_text())
    assert home == tab == ["+1 700 000 UZS", "+100 USD", "−50 USD", "−2 000 RUB"]
    assert mini_app.get("/api/dashboard/")["debts"]["by_currency"] == SEEDED_TOTALS
