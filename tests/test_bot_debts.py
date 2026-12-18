"""Долги в боте (задание C1): долг из ИИ-разбора пишется сервисом долгов одной транзакцией; голос, фото
или стикер вместо суммы не роняют обработчик. Обработчики зовутся напрямую, на тестовой базе (bot_db)."""
import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import debts as bot_debts
from bot.states.debt import PersonDebt
from conftest import SCENARIO_USER
from core.ai.parser import _validate_parsed, format_confirmation_text
from core.services import debts as service
from test_debt_service import assert_one_truth, database, fetch

pytestmark = pytest.mark.anyio


def parsed_debt(kind: str, person: str, amount, currency: str) -> dict:
    """Ответ ИИ-разбора на долг в формате core/ai/parser.py."""
    return {"type": kind, "amount": amount, "currency": currency, "person_name": person,
            "due_date": None, "description": None}


def confirm_press() -> MagicMock:
    """Нажатие «✅ Записать»: ответ бота — правка того же сообщения."""
    callback = MagicMock()
    callback.from_user.id = SCENARIO_USER
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()
    return callback


def reply(callback: MagicMock) -> str:
    return callback.message.edit_text.call_args.args[0]


@pytest.mark.parametrize("kind, amount, currency, shown, direction, operation, said", [
    ("debt_gave", 12.5, "USD", "12.50 USD", "they_owe", ("expense", "debt_given"), "Мне должен"),
    ("debt_gave", 300000, "UZS", "300,000 UZS", "they_owe", ("expense", "debt_given"), "Мне должен"),
    ("debt_received", 12.5, "USD", "12.50 USD", "i_owe", ("income", "debt_taken"), "Я должен"),
])
async def test_debt_from_parse_written_by_service(bot_db, fresh_engine, kind, amount, currency, shown,
                                                  direction, operation, said):
    callback = confirm_press()
    await bot_debts.save_debt_from_parsed(callback, parsed_debt(kind, "Сардор", amount, currency))

    assert shown in reply(callback)
    assert said in reply(callback)
    expected = f"{amount:.2f}"
    assert [(str(a), c, d) for a, c, d in await fetch(fresh_engine, "SELECT amount, currency, direction FROM debts")] \
        == [(expected, currency, direction)]
    assert [(str(a), p, t, s) for a, p, t, s in
            await fetch(fresh_engine, "SELECT amount, person_name, type, source FROM transactions")] \
        == [(expected, "Сардор", *operation)]
    assert [(r, str(a)) for r, a in await fetch(fresh_engine, "SELECT role, amount FROM debt_links")] \
        == [("issue", expected)]
    await assert_one_truth(fresh_engine)


async def test_debt_from_parse_failure_leaves_nothing(bot_db, fresh_engine, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("сбой записи операции")
    monkeypatch.setattr(service, "_operation", broken)

    with pytest.raises(RuntimeError):
        await bot_debts.save_debt_from_parsed(confirm_press(), parsed_debt("debt_received", "Ольга", 50, "USD"))

    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


@pytest.mark.parametrize("person, amount, currency", [("Жасур", 100, "EUR"), ("Жасур", 12.345, "USD"),
                                                      ("", 100, "UZS")])
async def test_debt_from_parse_refused_by_service(bot_db, fresh_engine, person, amount, currency):
    callback = confirm_press()
    await bot_debts.save_debt_from_parsed(callback, parsed_debt("debt_gave", person, amount, currency))

    assert "не записан" in reply(callback)
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


@pytest.mark.parametrize("handler, waiting", [
    (bot_debts.handle_person_income, PersonDebt.waiting_income_amount),
    (bot_debts.handle_person_expense, PersonDebt.waiting_expense_amount),
])
@pytest.mark.parametrize("kind", ["voice", "photo", "sticker"])
async def test_amount_not_text_keeps_waiting(handler, waiting, kind):
    state = FSMContext(storage=MemoryStorage(),
                       key=StorageKey(bot_id=1, chat_id=SCENARIO_USER, user_id=SCENARIO_USER))
    await state.set_state(waiting)
    await state.update_data(person_name="Сардор")
    message = MagicMock()
    message.text = None  # у голоса, фото и стикера текста нет
    message.from_user.id = SCENARIO_USER
    message.answer = AsyncMock()

    await handler(message, state)

    assert "текстом" in message.answer.call_args.args[0]
    assert await state.get_state() == waiting.state


@pytest.mark.parametrize("amount, currency, shown", [(12.5, "USD", "12.50 USD"), (300000, "UZS", "300,000 UZS")])
async def test_confirmation_card_amount_not_rounded(amount, currency, shown):
    assert shown in format_confirmation_text(parsed_debt("debt_gave", "Сардор", amount, currency))


@pytest.mark.parametrize("kind", ["expense", "income", "debt_gave", "debt_received"])
@pytest.mark.parametrize("raw_amount", ["NaN", "true", "Infinity", "-Infinity", "1" + "0" * 400])
async def test_not_a_number_amount_refused(kind, raw_amount):
    # json.loads пропускает NaN, Infinity и true — разбор должен отказать, карточка — не падать
    parsed = _validate_parsed(json.loads(
        f'{{"type": "{kind}", "amount": {raw_amount}, "currency": "USD", "person_name": "Сардор"}}'))

    assert parsed["type"] == "unknown"
    assert format_confirmation_text(parsed) == "❓ Не удалось распознать операцию"
