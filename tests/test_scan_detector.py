"""Обычная работа в Mini App не блокирует адрес; поиск несуществующих адресов по-прежнему ловится."""
import time
from unittest.mock import AsyncMock

import pytest

from api import main as api_main
from api.deps import get_owner_id
from conftest import CLIENT_IP, sign_init_data
from core.security import ids as IDS
from db.repositories.debt_repo import DebtRepository

DAY_AND_HOUR_AGO = 25 * 3600  # подпись Telegram действует 24 часа


@pytest.mark.anyio
@pytest.mark.parametrize("signed_ago", [0, DAY_AND_HOUR_AGO], ids=["fresh", "stale"])
async def test_signed_mini_app_requests_answered_404_do_not_block(make_client, signed_ago):
    """Защищает: 404 на запрос с подписью Telegram — не сканирование, в том числе для имени
    с косой чертой, адрес которого не совпадает ни с одним маршрутом, и с подписью старше суток."""
    init_data = sign_init_data(auth_date=int(time.time()) - signed_ago)
    async with make_client() as client:
        for _ in range(5):
            response = await client.get("/api/debts/persons/a%2Fb", headers={"X-Telegram-Init-Data": init_data})
            assert response.status_code == 404
    assert IDS.is_blocked(CLIENT_IP) == (False, "")


@pytest.mark.anyio
async def test_mini_app_open_longer_than_a_day_gets_401_without_blocking(make_client):
    """Защищает: Mini App, открытый дольше суток, получает 401 на каждый пинг, но адрес не блокируется:
    подпись Telegram верна, только устарела, — это не подбор подписи."""
    stale = sign_init_data(auth_date=int(time.time()) - DAY_AND_HOUR_AGO)
    async with make_client() as client:
        for _ in range(35):
            response = await client.post("/api/session/ping", headers={"X-Telegram-Init-Data": stale})
            assert response.status_code == 401
        assert (await client.get("/health")).status_code == 200
    assert CLIENT_IP not in IDS._auth_failures


@pytest.mark.anyio
async def test_record_not_found_on_existing_route_does_not_block(make_client, no_db, monkeypatch):
    """Защищает: 404 существующего маршрута (запись не найдена) — обычная работа."""
    api_main.app.dependency_overrides[get_owner_id] = lambda: 42
    monkeypatch.setattr(DebtRepository, "get_by_id", AsyncMock(return_value=None))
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
