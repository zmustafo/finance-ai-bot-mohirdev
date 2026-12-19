"""Команда /history в боте: общий обработчик текста в bot/handlers/transactions.py зарегистрирован раньше cmd_history,
и с v0.9.0 команда уходила на ИИ-разбор вместо выбора периода. Модель не вызывается: разбор подменён."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from bot.handlers import transactions as bot_transactions
from conftest import SCENARIO_USER

pytestmark = pytest.mark.anyio


async def test_history_command_shows_period_choice(monkeypatch):
    """/history через роутер transactions: бот предлагает период — «Сегодня», «7 дней», «Месяц»; ИИ-разбор не вызван."""
    parse = AsyncMock(return_value={"type": "unknown", "message": ""})
    monkeypatch.setattr(bot_transactions, "parse_text", parse)
    monkeypatch.setattr(bot_transactions, "open_debt_names", AsyncMock(return_value=[]))
    message = MagicMock(spec=Message)  # фильтр Command берёт только Message
    message.text, message.caption = "/history", None
    message.from_user, message.chat = MagicMock(id=SCENARIO_USER), MagicMock(do=AsyncMock())
    message.answer = AsyncMock()
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=SCENARIO_USER, user_id=SCENARIO_USER))

    await bot_transactions.router.message.trigger(message, state=state, raw_state=None, bot=MagicMock())

    parse.assert_not_awaited()
    keyboard = message.answer.await_args.kwargs["reply_markup"]
    assert [button.callback_data for button in keyboard.inline_keyboard[0]] == ["hist:today", "hist:week", "hist:month"]
