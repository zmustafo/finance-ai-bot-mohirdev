"""Данные входа Telegram (initData) — только в заголовке: адреса запросов пишутся в журналы."""
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from api import main as api_main
from api.deps import get_db

ROOT = Path(__file__).resolve().parent.parent


def recording_db() -> MagicMock:
    db = MagicMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    api_main.app.dependency_overrides[get_db] = lambda: db
    return db


@pytest.mark.anyio
async def test_session_end_takes_init_data_only_from_header(make_client, init_data):
    """Защищает: закрытие сессии не принимает данные входа из адреса и не трогает по ним базу."""
    db = recording_db()
    async with make_client() as client:
        response = await client.post("/api/session/end", params={"session_id": 1, "init_data": init_data})
    assert response.json() == {"ok": False, "reason": "no auth"}
    db.execute.assert_not_called()


@pytest.mark.anyio
async def test_session_end_works_with_header(make_client, init_data):
    """Защищает: закрытие сессии с заголовком X-Telegram-Init-Data работает, как раньше."""
    db = recording_db()
    async with make_client() as client:
        response = await client.post(
            "/api/session/end", params={"session_id": 1}, headers={"X-Telegram-Init-Data": init_data}
        )
    assert response.json() == {"ok": True}
    db.execute.assert_called()


def test_mini_app_sends_init_data_only_in_header():
    """Защищает: Mini App не кладёт initData в адрес; закрытие — fetch с keepalive и заголовком."""
    app_source = (ROOT / "mini_app/src/App.tsx").read_text(encoding="utf-8")
    client_source = (ROOT / "mini_app/src/api/client.ts").read_text(encoding="utf-8")
    for source in (app_source, client_source):
        assert "init_data=" not in source
        assert "sendBeacon" not in source
    assert "keepalive: true" in app_source
    assert "'X-Telegram-Init-Data': initData" in app_source
