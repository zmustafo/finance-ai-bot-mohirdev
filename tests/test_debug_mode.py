"""Вход в API — только по подписи Telegram в любом режиме; docker-compose открывает порты только на этой машине."""
import re
from pathlib import Path

import pytest

from config.settings import Settings, settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.anyio
async def test_request_without_init_data_is_rejected_in_debug_mode(make_client, no_db, monkeypatch):
    """Защищает: без подписанного initData запрос получает 401 и при DEBUG=true — пользователь не подставляется."""
    monkeypatch.setattr(settings, "debug", True)
    async with make_client() as client:
        response = await client.get("/api/debts/persons")
    assert response.status_code == 401


def test_start_does_not_need_owner_id(monkeypatch):
    """Защищает: запуску не нужен номер владельца (OWNER_TELEGRAM_ID): вход только по подписи Telegram,
    номер владельца входа не даёт ни в каком режиме."""
    monkeypatch.delenv("OWNER_TELEGRAM_ID", raising=False)
    Settings(_env_file=None)  # без .env: только вымышленные настройки тестов


def test_compose_publishes_ports_only_on_this_machine():
    """Защищает: docker-compose открывает порты базы и API только на 127.0.0.1."""
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    published = re.findall(r'^\s*-\s*"([^"]*:\d+)"', compose, flags=re.M)
    assert len(published) == 2
    assert all(port.startswith("127.0.0.1:") for port in published), published


def test_mini_app_sends_init_data_in_every_mode():
    """Защищает: Mini App шлёт подпись Telegram и в режиме разработки — без неё API не пускает."""
    client_source = (ROOT / "mini_app/src/api/client.ts").read_text(encoding="utf-8")
    assert re.search(r"if \(initData\) \{\s*config\.headers\['X-Telegram-Init-Data'\] = initData", client_source)
