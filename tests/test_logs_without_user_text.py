"""В журнал не идёт текст пользователя: только служебное (есть ли результат, длина, номер записи)."""
import logging

import pytest

from api import main as api_main
from api.deps import get_owner_id
from fakes import run_budget_alerts, run_voice

USER_TEXT = "Тестовому Человеку дал 500 тысяч"


@pytest.mark.anyio
async def test_voice_input_is_logged_without_recognized_text(monkeypatch, caplog):
    """Защищает: журнал распознавания голоса пишет длину результата, а не сам текст."""
    caplog.set_level(logging.INFO)
    await run_voice(monkeypatch, USER_TEXT, {"type": "unknown"})
    assert "STT" in caplog.text
    assert USER_TEXT not in caplog.text


@pytest.mark.anyio
async def test_validation_errors_are_logged_without_submitted_values(make_client, no_db, caplog):
    """Защищает: ошибка проверки запроса (422) пишет в журнал поле и вид ошибки, без введённых значений."""
    caplog.set_level(logging.INFO)
    api_main.app.dependency_overrides[get_owner_id] = lambda: 42
    async with make_client() as client:
        in_body = await client.post("/api/budgets/", json={"category": USER_TEXT})
        in_path = await client.post(f"/api/debts/{USER_TEXT}/pay", json={})
    assert (in_body.status_code, in_path.status_code) == (422, 422)
    assert "/api/debts/{debt_id}/pay" in caplog.text
    assert USER_TEXT not in caplog.text


@pytest.mark.anyio
async def test_budget_alert_is_logged_without_category_name(monkeypatch, caplog):
    """Защищает: журнал уведомлений о бюджете пишет номер бюджета, а не название категории."""
    caplog.set_level(logging.INFO)
    await run_budget_alerts(monkeypatch, USER_TEXT)
    assert "budget alert" in caplog.text
    assert USER_TEXT not in caplog.text
