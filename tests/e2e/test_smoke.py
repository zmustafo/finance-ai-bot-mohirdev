"""Дымовой тест обвязки браузерного автотеста (tests/e2e/conftest.py) — задел этапа 4 (docs/STAGES.md)."""
from scenario_steps import MINI_APP_START


def test_smoke_mini_app_opens_with_debts_tab(mini_app):
    """Защищает обвязку этапа 4: собранный Mini App открывается в Edge с заглушкой Telegram и подписанным initData,
    вкладка «Долги» (кнопка нижнего меню по роли и имени) открывается, получает ответ API долгов и показывает
    заголовок нового экрана «Долги»; ошибок страницы и консоли нет; сценарий — два шага."""
    run = mini_app.start("дымовой")
    run.check(not mini_app.errors, "падение", "ошибки страницы")

    assert run.steps == list(MINI_APP_START)
    assert run.errors == [], mini_app.errors
