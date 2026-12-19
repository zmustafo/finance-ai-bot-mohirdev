"""C6: имя ИИ-модели живёт в одной настройке settings.ai_model, а пять вызовов модели читают его в момент вызова.
Ответ модели подменён (messages.create клиента модуля), живой модели и сети нет."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from api.routers import ai_chat
from config.settings import Settings, settings
from conftest import SCENARIO_USER
from core.ai import analytics, parser, pulse, vision

pytestmark = pytest.mark.anyio

FAKE_MODEL = "test-model-c6"  # вымышленное имя: в коде его нет, значит вызов взял его из настройки
PULSE_USER = SCENARIO_USER + 3  # отдельный вымышленный пользователь: данных сценариев у него нет
ROOT = Path(__file__).resolve().parent.parent


def fake_create(monkeypatch, client, text: str) -> AsyncMock:
    monkeypatch.setattr(settings, "ai_model", FAKE_MODEL)
    create = AsyncMock(return_value=SimpleNamespace(content=[SimpleNamespace(text=text)]))
    monkeypatch.setattr(client.messages, "create", create)
    return create


def model_of(create: AsyncMock) -> str:
    create.assert_awaited_once()
    return create.await_args.kwargs["model"]


async def test_parse_text_reads_model_setting(monkeypatch):
    create = fake_create(monkeypatch, parser.client, '{"type": "unknown", "message": "нет"}')
    await parser.parse_text("кофе 20000")
    assert model_of(create) == FAKE_MODEL


async def test_monthly_report_reads_model_setting(monkeypatch):
    create = fake_create(monkeypatch, analytics.client, "Отчёт")
    assert await analytics.generate_monthly_report({"income": 0, "expense": 0}, []) == "Отчёт"
    assert model_of(create) == FAKE_MODEL


async def test_pulse_reads_model_setting(monkeypatch, scenario_sessions):
    create = fake_create(monkeypatch, pulse.client, "Пульс")
    monkeypatch.setattr(pulse, "should_send_pulse", AsyncMock(return_value=True))
    async with scenario_sessions() as session:
        assert await pulse.generate_pulse(PULSE_USER, session, lang="ru") == "Пульс"
    assert model_of(create) == FAKE_MODEL


async def test_receipt_reads_model_setting(monkeypatch):
    create = fake_create(monkeypatch, vision.client, '{"type": "unknown", "message": "нет"}')
    await vision.parse_receipt(b"\xff\xd8 not really a jpeg")
    assert model_of(create) == FAKE_MODEL


async def test_ai_chat_reads_model_setting(monkeypatch, api):
    create = fake_create(monkeypatch, ai_chat._client, "Ответ")
    response = await api.post("/api/ai/chat", json={"message": "сколько я потратил?"})
    assert response.status_code == 200, response.text
    assert model_of(create) == FAKE_MODEL


def test_model_name_only_in_settings():
    files = [path for folder in ("core", "api", "bot") for path in (ROOT / folder).rglob("*.py")]
    hits = [path.relative_to(ROOT).as_posix() for path in files if "claude-haiku" in path.read_text(encoding="utf-8")]
    assert hits == []
    assert "claude-haiku" in (ROOT / "config" / "settings.py").read_text(encoding="utf-8")


def test_empty_model_name_stops_start(monkeypatch):
    """Пустое AI_MODEL= в окружении или пустое имя в коде — ошибка проверки настроек, а не вызов модели без имени;
    имя из одних пробелов — тоже пустое: пробелы по краям обрезаются."""
    for empty in ("", "   "):
        with pytest.raises(ValidationError, match="ai_model"):
            Settings(ai_model=empty)
        monkeypatch.setenv("AI_MODEL", empty)
        with pytest.raises(ValidationError, match="ai_model"):
            Settings()
    assert Settings(ai_model=" claude-test ").ai_model == "claude-test"
