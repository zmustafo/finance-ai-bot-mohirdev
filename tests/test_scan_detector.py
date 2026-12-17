"""Детектор сканирования: ловит поиск несуществующих адресов, а обычную работу не блокирует."""
from unittest.mock import AsyncMock

import pytest

from api import main as api_main
from api.deps import get_owner_id
from conftest import CLIENT_IP
from core.security import ids as IDS
from db.repositories.debt_repo import DebtRepository


@pytest.mark.anyio
async def test_signed_mini_app_requests_answered_404_do_not_block(make_client, init_data):
    """Защищает: 404 на запрос с подписью Telegram — не сканирование, в том числе для имени
    с косой чертой, адрес которого не совпадает ни с одним маршрутом."""
    async with make_client() as client:
        for _ in range(5):
            response = await client.get("/api/debts/persons/a%2Fb", headers={"X-Telegram-Init-Data": init_data})
            assert response.status_code == 404
    assert IDS.is_blocked(CLIENT_IP) == (False, "")


@pytest.mark.anyio
async def test_record_not_found_on_existing_route_does_not_block(make_client, no_db, monkeypatch):
    """Защищает: 404 существующего маршрута (запись не найдена) — обычная работа."""
    api_main.app.dependency_overrides[get_owner_id] = lambda: 42
    monkeypatch.setattr(DebtRepository, "delete", AsyncMock(return_value=False))
    async with make_client() as client:
        for _ in range(5):
            response = await client.delete("/api/debts/999")
            assert response.status_code == 404
    assert IDS.is_blocked(CLIENT_IP) == (False, "")


@pytest.mark.anyio
async def test_requests_to_unknown_addresses_still_block(make_client):
    """Защищает: поиск несуществующих адресов без подписи по-прежнему блокирует адрес."""
    async with make_client() as client:
        for _ in range(3):
            await client.get("/api/no-such-address")
        response = await client.get("/health")
    assert response.status_code == 403
