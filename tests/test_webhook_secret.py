"""Режим вебхука: секрет Telegram передаёт в заголовке X-Telegram-Bot-Api-Secret-Token, а не в адресе;
сервер не ведёт журнал запросов и предупреждает при запуске, если не задан доверенный прокси."""
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import uvicorn

import bot.main as bot_main
import core.bot_instance as bot_instance
import main as app_main
from api.routers import webhook
from bot.schedulers import daily_pulse
from config.settings import settings

SECRET = "test-webhook-secret_123"
UPDATE = {"update_id": 1}


@pytest.fixture
def dispatcher(monkeypatch):
    """Бот и диспетчер вебхука подменены: видно, передано ли обновление дальше."""
    dp = SimpleNamespace(feed_update=AsyncMock())
    monkeypatch.setattr(settings, "webhook_secret", SECRET)
    monkeypatch.setattr(webhook, "_bot", MagicMock())
    monkeypatch.setattr(webhook, "_dp", dp)
    return dp


@pytest.mark.anyio
async def test_webhook_accepts_update_with_secret_header(make_client, dispatcher):
    """Защищает: обновление с верным заголовком секрета принимается и передаётся боту."""
    async with make_client() as client:
        response = await client.post("/webhook", json=UPDATE, headers={"X-Telegram-Bot-Api-Secret-Token": SECRET})
    assert response.status_code == 200
    dispatcher.feed_update.assert_awaited_once()


@pytest.mark.anyio
async def test_webhook_rejects_update_without_correct_secret_header(make_client, dispatcher):
    """Защищает: без верного заголовка секрета обновление не принимается (403), секрет в адресе не действует."""
    async with make_client() as client:
        missing = await client.post("/webhook", json=UPDATE)
        wrong = await client.post("/webhook", json=UPDATE, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})
        in_path = await client.post(f"/webhook/{SECRET}", json=UPDATE)
    assert (missing.status_code, wrong.status_code) == (403, 403)
    assert in_path.status_code != 200
    dispatcher.feed_update.assert_not_awaited()


@pytest.fixture
def startup(monkeypatch):
    """Запуск в режиме вебхука без базы, Telegram и сервера: виден вызов set_webhook."""
    bot = SimpleNamespace(set_webhook=AsyncMock())
    monkeypatch.setattr(settings, "webhook_url", "https://bot.example")
    monkeypatch.setattr(app_main, "_init_db", AsyncMock())
    monkeypatch.setattr(bot_main, "create_bot", AsyncMock(return_value=(bot, MagicMock())))
    monkeypatch.setattr(daily_pulse, "create_scheduler", lambda b: MagicMock())
    monkeypatch.setattr(bot_instance, "set_bot", lambda b: None)
    monkeypatch.setattr(webhook, "_bot", None)
    monkeypatch.setattr(webhook, "_dp", None)
    monkeypatch.setattr(uvicorn, "Server", lambda config: SimpleNamespace(serve=AsyncMock()))
    return bot


@pytest.mark.anyio
async def test_webhook_is_registered_with_secret_token_not_in_url(startup, monkeypatch, caplog):
    """Защищает: вебхук ставится с secret_token, а в адресе и журнале секрета нет."""
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "webhook_secret", SECRET)
    await app_main.run_webhook()
    startup.set_webhook.assert_awaited_once_with("https://bot.example/webhook", secret_token=SECRET)
    assert SECRET not in caplog.text


@pytest.mark.anyio
async def test_webhook_mode_does_not_start_without_secret(startup, monkeypatch):
    """Защищает: без WEBHOOK_SECRET режим вебхука не запускается — понятная ошибка при старте."""
    monkeypatch.setattr(settings, "webhook_secret", "")
    monkeypatch.setattr(app_main, "_init_db", AsyncMock(side_effect=AssertionError("запуск продолжился")))
    with pytest.raises(SystemExit, match="WEBHOOK_SECRET"):
        await app_main.run_webhook()
    startup.set_webhook.assert_not_awaited()


@pytest.mark.anyio
async def test_webhook_server_keeps_no_request_log(startup, monkeypatch):
    """Защищает: сервер в режиме вебхука не ведёт журнал запросов: в адресах запросов бывают имена."""
    monkeypatch.setattr(settings, "webhook_secret", SECRET)
    configs = []
    monkeypatch.setattr(uvicorn, "Server", lambda config: configs.append(config) or SimpleNamespace(serve=AsyncMock()))
    await app_main.run_webhook()
    assert configs[0].access_log is False


@pytest.mark.anyio
@pytest.mark.parametrize("trusted, warned", [("", True), ("203.0.113.1", False)], ids=["not-set", "set"])
async def test_webhook_start_warns_when_trusted_proxy_is_not_set(startup, monkeypatch, caplog, trusted, warned):
    """Защищает: без FORWARDED_ALLOW_IPS запуск вебхука предупреждает в журнале, что за прокси у всех
    пользователей будет один адрес; с настройкой — не предупреждает."""
    monkeypatch.setattr(settings, "webhook_secret", SECRET)
    monkeypatch.setattr(settings, "forwarded_allow_ips", trusted)
    await app_main.run_webhook()
    assert ("FORWARDED_ALLOW_IPS" in caplog.text) is warned
