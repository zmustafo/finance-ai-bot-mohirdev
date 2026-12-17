"""Текст пользователя в сообщениях с разметкой HTML экранирован и показывается как набран."""
from html import escape
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from bot.handlers import debts
from core.ai.parser import format_confirmation_text
from fakes import fake_session, run_budget_alerts, run_voice

USER_TEXT = "<Тест & Ко>"
SHOWN = escape(USER_TEXT)


@pytest.mark.parametrize("parsed", [
    {"type": "expense", "amount": 1000, "currency": "UZS", "category": USER_TEXT,
     "description": USER_TEXT, "date": "2026-12-17"},
    {"type": "income", "amount": 1000, "currency": "UZS", "source": USER_TEXT, "date": "2026-12-17"},
    {"type": "debt_gave", "amount": 1000, "currency": USER_TEXT, "person_name": USER_TEXT, "due_date": USER_TEXT},
])
def test_confirmation_card_shows_user_text_as_typed(parsed):
    """Защищает: карточка подтверждения показывает категорию, описание, источник и имя как набраны."""
    text = format_confirmation_text(parsed)
    assert SHOWN in text
    assert USER_TEXT not in text


@pytest.mark.anyio
@pytest.mark.parametrize("action", ["view", "income", "expense"])
async def test_person_card_shows_name_as_typed(monkeypatch, action):
    """Защищает: карточка человека в долгах показывает имя (и валюту долга) как набраны."""
    persons = [{"person_name": USER_TEXT, "they_owe": {USER_TEXT: 100.0}, "i_owe": {}, "active_count": 1}]
    repo = SimpleNamespace(get_persons_summary=AsyncMock(return_value=persons))
    monkeypatch.setattr(debts, "async_session_maker", fake_session)
    monkeypatch.setattr(debts, "DebtRepository", lambda session: repo)
    callback = MagicMock(data=f"person:{action}:0")
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()
    await debts.handle_person_callback(callback, AsyncMock())
    text = callback.message.edit_text.await_args.args[0]
    assert SHOWN in text
    assert USER_TEXT not in text


@pytest.mark.anyio
async def test_voice_replies_show_recognized_text_as_said(monkeypatch):
    """Защищает: ответы на голосовое показывают распознанный текст как сказан."""
    message = await run_voice(monkeypatch, USER_TEXT, {"type": "unknown"})
    texts = [call.args[0] for call in message.answer.await_args_list]
    assert len(texts) == 2  # «Распознал» и «Не смог определить операцию»
    assert all(SHOWN in text and USER_TEXT not in text for text in texts)


@pytest.mark.anyio
async def test_budget_alert_shows_category_as_typed(monkeypatch):
    """Защищает: уведомление о бюджете показывает категорию как набрана."""
    send = await run_budget_alerts(monkeypatch, USER_TEXT)
    text = send.await_args.kwargs["text"]
    assert SHOWN in text
    assert USER_TEXT not in text
