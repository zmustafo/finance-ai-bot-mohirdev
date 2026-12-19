"""Текст пользователя в сообщениях с разметкой HTML экранирован и показывается как набран."""
import io
from decimal import Decimal
from html import escape
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from api.routers import reports
from bot.handlers import debts
from core.ai.parser import format_confirmation_text
from core.services.debts import Person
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
    person = Person(USER_TEXT, {("they_owe", USER_TEXT): Decimal(100)}, {}, ())
    monkeypatch.setattr(debts, "async_session_maker", fake_session)
    monkeypatch.setattr(debts, "_lang", AsyncMock(return_value=debts._T["ru"]))
    monkeypatch.setattr(debts, "list_people", AsyncMock(return_value=[person]))
    monkeypatch.setattr(debts, "person_history", AsyncMock(return_value=[]))
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))
    await state.update_data(people=[USER_TEXT])  # список показан по /debts
    callback = MagicMock(data=f"person:{action}:0")
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()
    await debts.handle_person_callback(callback, state)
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


@pytest.mark.anyio
@pytest.mark.parametrize("report", ["debts", "transactions"])
async def test_report_caption_shows_user_text_as_typed(monkeypatch, report):
    """Защищает: подпись к файлу отчёта показывает имя человека и название периода как набраны."""
    bot = SimpleNamespace(send_document=AsyncMock())
    tx_repo = SimpleNamespace(get_all_for_report=AsyncMock(return_value=[]))
    person = Person(USER_TEXT, {}, {}, (SimpleNamespace(),))  # операций нет, один долг
    report_repo = SimpleNamespace(create=AsyncMock(return_value=SimpleNamespace(id=1)))
    monkeypatch.setattr(reports, "get_bot", lambda: bot)
    monkeypatch.setattr(reports, "async_session_maker", fake_session)
    monkeypatch.setattr(reports, "TransactionRepository", lambda session: tx_repo)
    monkeypatch.setattr(reports.service, "person_history", AsyncMock(return_value=[]))
    monkeypatch.setattr(reports.service, "list_people", AsyncMock(return_value=[person]))
    monkeypatch.setattr(reports, "ReportRepository", lambda session: report_repo)
    monkeypatch.setattr(reports, "build_debt_report", lambda *args: io.BytesIO(b"xlsx"))
    monkeypatch.setattr(reports, "build_transaction_report", lambda *args: io.BytesIO(b"xlsx"))
    if report == "debts":
        result = await reports.create_debt_report(USER_TEXT, user_id=42)
    else:
        body = reports.TransactionReportRequest(date_from="2026-12-01", date_to="2026-12-17", period_label=USER_TEXT)
        result = await reports.create_transaction_report(body, user_id=42)
    assert result["ok"] is True
    caption = bot.send_document.await_args.kwargs["caption"]
    assert SHOWN in caption
    assert USER_TEXT not in caption
