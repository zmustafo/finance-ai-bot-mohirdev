"""В журнал не идёт текст пользователя: только служебное (есть ли результат, длина, номер записи)."""
import logging
from unittest.mock import AsyncMock

import pytest

from api import main as api_main
from api.deps import get_owner_id
from db.base import engine
from db.repositories.debt_repo import DebtRepository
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


@pytest.mark.anyio
@pytest.mark.parametrize("first", [f"/api/{USER_TEXT}", f"/{USER_TEXT}.php"], ids=["unknown-address", "trap"])
async def test_security_log_has_reason_without_request_address(make_client, caplog, first):
    """Защищает: журнал защиты пишет адрес клиента и причину блокировки, но не адрес запроса:
    в нём бывают имена и другой текст пользователя."""
    caplog.set_level(logging.INFO)
    async with make_client() as client:
        for _ in range(3):
            await client.get(first)
        response = await client.get(f"/api/debts/persons/{USER_TEXT}")
    assert response.status_code == 403
    assert "IDS" in caplog.text
    assert USER_TEXT not in caplog.text


@pytest.mark.anyio
async def test_server_error_is_logged_with_route_template(make_client, no_db, monkeypatch, caplog):
    """Защищает: ошибка сервера (500) пишет в журнал шаблон маршрута, а не адрес запроса с именем."""
    caplog.set_level(logging.INFO)
    api_main.app.dependency_overrides[get_owner_id] = lambda: 42
    monkeypatch.setattr(DebtRepository, "get_by_person", AsyncMock(side_effect=RuntimeError("test failure")))
    async with make_client() as client:
        response = await client.get(f"/api/debts/persons/{USER_TEXT}")
    assert response.status_code == 500
    assert "/api/debts/persons/{person_name}" in caplog.text
    assert USER_TEXT not in caplog.text


def test_database_errors_are_logged_without_query_values():
    """Защищает: ошибка базы попадает в журнал без значений запроса (в них текст пользователя);
    значения видны только при DEBUG=true на своей машине."""
    assert engine.sync_engine.hide_parameters is True
