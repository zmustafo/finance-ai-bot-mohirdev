"""Сбой загрузки карточки человека (задание B8, недочёт F11): при отказе GET /api/debts/persons/{имя} карточка
показывает причину и «Повторить», а не пустой экран с «Удалить человека»; тихая перезагрузка после действия при
сбое не стирает карточку. Сбой — перехват страницы только на GET карточки, прочие запросы идут обвязке
tests/e2e/conftest.py. Данные — демо-засев scripts/seed_demo.py, как в tests/e2e/test_debts_wiring.py."""
import re

import pytest

from e2e.conftest import shot

expect = pytest.importorskip("playwright.sync_api", reason="нет пакета playwright").expect

PERSON_GET = "**/api/debts/persons/*"
ERROR = {"ru": ("Не удалось загрузить долги", "Ошибка соединения", "Повторить"),  # debtsList.errTitle, debts.errConn,
         "uz": ("Qarzlarni yuklab bo'lmadi", "Ulanish xatosi", "Qayta urinish")}  # debtsList.retry — mini_app/src/i18n.ts
NO_ERROR_BUTTONS = ('[data-act="del-person"]', '[data-act="open-report"]', ".acts")


def _fail_person_get(route) -> None:
    """GET карточки — ответ 500; прочие запросы (закрыть, удалить) — дальше, обработчику обвязки."""
    if route.request.method == "GET":
        route.fulfill(status=500, content_type="application/json", body='{"detail": "test failure"}')
    else:
        route.fallback()


def _open_failed_person(app, name: str) -> None:
    """Список открыт, GET карточки отвечает 500; нажатие на человека — на экране состояние сбоя."""
    with app.expect_status(500):
        app.page.get_by_role("button", name=re.compile(rf"^{name}\s")).first.click()
        expect(app.page.get_by_role("alert")).to_contain_text(ERROR[app.lang][0])


def _assert_error_state(app, name: str) -> None:
    page = app.page
    title, reason, retry = ERROR[app.lang]
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text(title)
    expect(alert).to_contain_text(reason)
    expect(alert.get_by_role("button", name=retry, exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name=name, level=1)).to_be_visible()
    expect(page.locator(".debts-person")).to_have_attribute("data-state", "error")
    for selector in NO_ERROR_BUTTONS:
        expect(page.locator(f".debts-person {selector}")).to_have_count(0)


def test_person_load_failure_retry_and_back(mini_app):
    """Сбой первой загрузки: причина и «Повторить», нет «Удалить человека», новых долгов и «Отчёт»; «Назад» — к
    списку; перехват снят — «Повторить» показывает карточку."""
    mini_app.seed()
    mini_app.open_app()
    mini_app.open_debts_tab()
    page = mini_app.page
    page.route(PERSON_GET, _fail_person_get)

    _open_failed_person(mini_app, "Тимур")
    _assert_error_state(mini_app, "Тимур")
    for name in ("Удалить человека", "Я дал в долг", "Я взял в долг", "📊 Отчёт"):
        expect(page.get_by_role("button", name=name, exact=True)).to_have_count(0)

    page.get_by_role("button", name="Назад", exact=True).click()
    expect(page.get_by_role("heading", name="Долги", level=1)).to_be_visible()
    expect(page.get_by_role("region", name="Итого по валютам")).to_contain_text("+1 700 000 UZS")

    _open_failed_person(mini_app, "Тимур")
    page.unroute(PERSON_GET, _fail_person_get)
    page.get_by_role("button", name="Повторить", exact=True).click()
    expect(page.get_by_role("heading", name="История операций")).to_be_visible()
    expect(page.get_by_role("button", name="Частичный возврат: остаток 1 500 000 UZS")).to_be_visible()
    for name in ("Я дал в долг", "Я взял в долг", "📊 Отчёт"):
        expect(page.get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(page.get_by_role("alert")).to_have_count(0)
    expect(page.locator(".debts-person")).to_have_attribute("data-state", "ready")


def test_person_quiet_reload_failure_keeps_card(mini_app):
    """Карточка открыта, затем GET карточки отвечает 500: «Я дал в долг» и сохранение — долг в базе, тихая
    перезагрузка не удалась: прежняя карточка осталась, внизу «Ошибка соединения» (экран устарел, иначе человек
    сохранит долг ещё раз); перехват снят — следующая тихая загрузка обновляет карточку и убирает сообщение."""
    mini_app.seed()
    mini_app.open_app()
    mini_app.open_debts_tab()
    page = mini_app.page
    page.get_by_role("button", name=re.compile(r"^Азиз\s")).first.click()
    expect(page.get_by_role("heading", name="История операций")).to_be_visible()
    history = page.get_by_role("region", name="История операций").get_by_role("listitem")
    expect(history).to_have_count(1)
    page.route(PERSON_GET, _fail_person_get)

    with mini_app.expect_status(500), page.expect_console_message(lambda m: "status of 500" in m.text):
        page.get_by_role("button", name="Я дал в долг", exact=True).click()
        sheet = page.get_by_role("dialog", name="Новый долг")
        sheet.get_by_label("Сумма").fill("50000")
        sheet.get_by_role("button", name="✓ Сохранить").click()
        expect(sheet).to_be_hidden()
    # отказ без обработчика приходит ошибкой страницы позже строки консоли — даём странице довести цепочку
    page.evaluate("() => new Promise(resolve => setTimeout(resolve, 300))")

    expect(page.get_by_role("button", name="Частичный возврат: остаток 200 000 UZS")).to_be_visible()
    expect(history).to_have_count(1)
    expect(page.get_by_role("alert")).to_have_text("Ошибка соединения")
    expect(page.locator(".debts-person")).to_have_attribute("data-state", "ready")
    assert mini_app.get("/api/debts/persons/Азиз")["they_owe"] == {"UZS": 250_000}

    page.unroute(PERSON_GET, _fail_person_get)
    page.get_by_role("button", name="Я дал в долг", exact=True).click()
    sheet = page.get_by_role("dialog", name="Новый долг")
    sheet.get_by_label("Сумма").fill("10000")
    sheet.get_by_role("button", name="✓ Сохранить").click()
    expect(page.get_by_role("button", name="Частичный возврат: остаток 260 000 UZS")).to_be_visible()
    expect(history).to_have_count(3)
    expect(page.get_by_role("alert")).to_have_count(0)


def _give_debt(page, amount: str) -> None:
    """Карточка открыта: «Я дал в долг», сумма, «✓ Сохранить» — лист закрылся."""
    page.get_by_role("button", name="Я дал в долг", exact=True).click()
    sheet = page.get_by_role("dialog", name="Новый долг")
    sheet.get_by_label("Сумма").fill(amount)
    sheet.get_by_role("button", name="✓ Сохранить").click()
    expect(sheet).to_be_hidden()


def test_person_late_reload_answer_does_not_overwrite_newer_card(mini_app):
    """Две тихие перезагрузки карточки подряд, ответ первой пришёл после второй (медленная сеть): на карточке
    остаются данные второй — остаток 260 000 и три операции. Поздний ответ — снимок сервера на момент первого
    запроса: 250 000 и две операции; он карточку не затирает, иначе человек увидит прежний остаток и сохранит
    долг ещё раз (замечание независимой проверки выпуска 0.15.0)."""
    mini_app.seed()
    mini_app.open_app()
    mini_app.open_debts_tab()
    page = mini_app.page
    page.get_by_role("button", name=re.compile(r"^Азиз\s")).first.click()
    history = page.get_by_role("region", name="История операций").get_by_role("listitem")
    expect(history).to_have_count(1)
    held = []

    def hold_first_get(route) -> None:
        if route.request.method == "GET" and not held:
            held.append((route, route.fetch()))  # ответ сервера на момент запроса — странице позже
        else:
            route.fallback()

    page.route(PERSON_GET, hold_first_get)
    _give_debt(page, "50000")
    for _ in range(50):  # перехват срабатывает внутри вызовов Playwright — ждём GET после сохранения
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "GET карточки после сохранения не пришёл"
    _give_debt(page, "10000")
    expect(page.get_by_role("button", name="Частичный возврат: остаток 260 000 UZS")).to_be_visible()
    expect(history).to_have_count(3)

    route, stale = held[0]
    route.fulfill(response=stale)
    page.evaluate("() => new Promise(resolve => setTimeout(resolve, 300))")

    expect(page.get_by_role("button", name="Частичный возврат: остаток 250 000 UZS")).to_have_count(0)
    expect(page.get_by_role("button", name="Частичный возврат: остаток 260 000 UZS")).to_be_visible()
    expect(history).to_have_count(3)


@pytest.mark.parametrize("mini_app", [{"lang": lang, "theme": theme} for lang in ("ru", "uz")
                                      for theme in ("light", "dark")], indirect=True, ids=lambda p: "-".join(p.values()))
def test_person_load_failure_screen(mini_app, tmp_path):
    """Состояние сбоя на двух языках и в двух темах: причина, «Повторить», «Назад»; снимок 390×844."""
    mini_app.seed()
    mini_app.open_app()
    mini_app.open_debts_tab()
    mini_app.page.route(PERSON_GET, _fail_person_get)
    _open_failed_person(mini_app, "Тимур")
    _assert_error_state(mini_app, "Тимур")
    expect(mini_app.page.locator(".debts-person .back")).to_be_visible()
    # снимок — после анимации появления экрана, а не на её середине
    mini_app.page.wait_for_function("document.getAnimations().every(a => a.playState !== 'running')")
    shot(mini_app.page, tmp_path, f"person-error-{mini_app.lang}-{mini_app.page.evaluate('Telegram.WebApp.colorScheme')}",
         full_page=False)
