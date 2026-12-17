"""Адрес клиента: X-Forwarded-For учитывается только от доверенного прокси (FORWARDED_ALLOW_IPS)."""
import pytest
import uvicorn

import main as app_main
from api import main as api_main
from conftest import CLIENT_IP
from config.settings import settings
from core.security import ids as IDS

OTHER_IP = "198.51.100.7"


@pytest.mark.anyio
async def test_rate_limit_counts_connection_address(make_client):
    """Защищает: лимит запросов считается по адресу соединения, заголовок его не обходит."""
    async with make_client() as client:
        codes = [
            (await client.post("/api/reports/transactions", headers={"X-Forwarded-For": f"198.51.100.{i}"})).status_code
            for i in range(6)
        ]
    assert codes[-1] == 429


@pytest.mark.anyio
async def test_block_applies_to_connection_address(make_client):
    """Защищает: блокировка IDS действует по адресу соединения."""
    IDS._block_ip(CLIENT_IP, "test", 900)
    async with make_client() as client:
        response = await client.get("/health", headers={"X-Forwarded-For": OTHER_IP})
    assert response.status_code == 403


@pytest.mark.anyio
async def test_admin_allow_list_checks_connection_address(make_client, monkeypatch):
    """Защищает: список разрешённых адресов админки сверяется с адресом соединения."""
    monkeypatch.setattr(settings, "admin_allowed_ips", OTHER_IP)
    async with make_client() as client:
        response = await client.get("/api/admin/overview", headers={"X-Forwarded-For": OTHER_IP})
    assert response.status_code == 404


@pytest.mark.anyio
async def test_auth_failures_are_counted_for_connection_address(make_client, no_db):
    """Защищает: неверная подпись засчитывается адресу соединения."""
    async with make_client() as client:
        await client.get(
            "/api/debts/persons", headers={"X-Telegram-Init-Data": "hash=bad", "X-Forwarded-For": OTHER_IP}
        )
    assert CLIENT_IP in IDS._auth_failures
    assert OTHER_IP not in IDS._auth_failures


@pytest.mark.anyio
async def test_address_behind_trusted_proxy_is_the_one_added_by_proxy(make_client, monkeypatch):
    """Защищает: за доверенным прокси адрес клиента — последний, который добавил прокси."""
    monkeypatch.setattr(settings, "forwarded_allow_ips", "10.0.0.0/8")
    monkeypatch.setattr(settings, "admin_allowed_ips", OTHER_IP)
    config = uvicorn.Config(api_main.app, log_config=None, **app_main.proxy_args())
    config.load()
    headers = {"X-Forwarded-For": f"203.0.113.99, {OTHER_IP}"}
    async with make_client(ip="10.1.2.3", app=config.loaded_app) as client:
        via_proxy = await client.get("/api/admin/overview", headers=headers)
    async with make_client(app=config.loaded_app) as client:
        direct = await client.get("/api/admin/overview", headers=headers)
    assert via_proxy.status_code == 503  # список адресов пройден; панель без пароля выключена
    assert direct.status_code == 404
