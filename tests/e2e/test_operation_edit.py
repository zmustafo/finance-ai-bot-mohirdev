"""Лист операции на экране «Мониторинг» в Edge на настоящем API: правка траты, которую уже удалили."""
import pytest

expect = pytest.importorskip("playwright.sync_api", reason="нет пакета playwright").expect

EXPENSE = "Обед до удаления"


def test_edit_of_removed_expense_says_record_gone(mini_app):
    """Защищает текст отказа листа операции (замечание проверки выпуска 0.14.0): правка траты, которую уже удалили
    в боте или на другом экране, — «Запись уже удалена» из словаря, а не «Долг не найден» из 404 договора API:
    трата долгом не была."""
    status, expense = mini_app.api("POST", "/api/transactions/", {"type": "expense", "amount": 42000,
                                                                   "currency": "UZS", "description": EXPENSE})
    assert status == 200, expense
    mini_app.open_app()
    page = mini_app.page
    page.get_by_role("button", name="Мониторинг", exact=True).click()
    page.get_by_text(EXPENSE).click()
    page.get_by_role("button", name="Редактировать").click()
    assert mini_app.api("DELETE", f"/api/transactions/{expense['id']}") == (200, {"deleted": True})

    with mini_app.expect_status(404):
        page.get_by_role("button", name="✓ Сохранить изменения").click()
        expect(page.get_by_text("Запись уже удалена")).to_be_visible()
    expect(page.get_by_text("Долг не найден")).to_have_count(0)
