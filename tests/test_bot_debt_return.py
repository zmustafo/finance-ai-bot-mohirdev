"""C4: ИИ-разбор узнаёт возврат долга (тип debt_return). Модель видит только имена людей с открытыми долгами
пользователя и коды валют; её ответ проверяется в Python. Карточки и записи возврата нет — это C5: бот отвечает,
как на нераспознанное. Ответ модели подменён (parser.client.messages.create), база — тестовая (bot_db)."""
import json
import logging
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import debts as bot_debts
from bot.handlers import transactions as bot_transactions
from bot.handlers import voice as bot_voice
from config.settings import settings
from conftest import SCENARIO_USER
from core.ai import parser
from core.services import debts as service
from fakes import voice_message
from test_debt_service import assert_one_truth, fetch

pytestmark = pytest.mark.anyio

OTHER_USER = 700000202  # второй вымышленный пользователь: его имена не должны попасть в запрос
DUE = datetime(2027, 3, 15)
REFUSED = {"type": "unknown", "message": "Не удалось распознать операцию"}


def model_answer(monkeypatch, answer: dict) -> AsyncMock:
    """Подмена модели: на любой запрос — answer строкой JSON. Возвращает подмену, чтобы прочитать запрос."""
    create = AsyncMock(return_value=SimpleNamespace(content=[SimpleNamespace(text=json.dumps(answer))]))
    monkeypatch.setattr(parser.client.messages, "create", create)
    return create


def debt_return(person: str = "азиз", amount=50000, currency: str = "UZS", direction: str = "they_owe") -> dict:
    return {"type": "debt_return", "person_name": person, "amount": amount, "currency": currency,
            "direction": direction}


async def give(sessions, person: str, amount: str = "200000", currency: str = "UZS", direction: str = "they_owe",
               user: int = SCENARIO_USER, due_date=None) -> None:
    async with sessions() as session:
        await service.issue_debt(session, user_id=user, direction=direction, person_name=person,
                                 amount=Decimal(amount), currency=currency, due_date=due_date)


async def names_block(monkeypatch, names) -> str:
    """Что parse_text дописал к системному тексту, когда получил names; без names запрос прежний."""
    create = model_answer(monkeypatch, {"type": "unknown"})
    await parser.parse_text("Азиз вернул 50 000", names=names)
    await parser.parse_text("Азиз вернул 50 000")
    with_names, without = (call.kwargs for call in create.call_args_list)
    assert with_names["messages"] == without["messages"] == [{"role": "user", "content": "Азиз вернул 50 000"}]
    assert with_names["system"].startswith(without["system"])
    return with_names["system"][len(without["system"]):]


def listed_names(block: str) -> list[str]:
    """Список имён JSON из блока: отдельная строка, начинается с «[»."""
    return json.loads(next(line for line in block.splitlines() if line.startswith("[")))


# --- Запрос к модели: имена и коды, без сумм, сроков и номеров ----------------------------------------------

async def test_prompt_has_open_debt_names_and_codes_only(bot_db, scenario_sessions, monkeypatch):
    await give(scenario_sessions, "Азиз", due_date=DUE)

    block = await names_block(monkeypatch, await bot_debts.open_debt_names(SCENARIO_USER))

    assert listed_names(block) == ["Азиз"]
    assert all(code in block for code in service.CURRENCIES)
    # сумм, сроков и номеров нет: в блоке ни одной цифры (200000, 200,000, 2027-03-15, номер долга)
    assert not any(ch.isdigit() for ch in block), block


async def test_names_in_prompt_one_line_and_limited(monkeypatch):
    block = await names_block(monkeypatch, ["Али\nВали\x00", "Я" * 300])

    assert listed_names(block) == ["Али Вали ", "Я" * parser._MAX_PROMPT_NAME_LEN]
    assert "Али\nВали" not in block

    many = await names_block(monkeypatch, [f"Человек {i}" for i in range(60)])
    assert len(listed_names(many)) == parser._MAX_PROMPT_NAMES <= 50


# --- Ответ модели проверяется в Python ------------------------------------------------------------------------

@pytest.mark.parametrize("person, amount, currency, direction, expected_amount", [
    ("азиз", 50000, "UZS", "they_owe", "50000"),
    (" А ЗИЗ ", 12.5, "USD", "i_owe", "12.5"),
])
async def test_debt_return_takes_name_from_list(monkeypatch, person, amount, currency, direction, expected_amount):
    model_answer(monkeypatch, debt_return(person, amount, currency, direction))

    parsed = await parser.parse_text("Азиз вернул", names=["Азиз", "Бобур"])

    assert parsed == {"type": "debt_return", "person_name": "Азиз", "amount": expected_amount,
                      "currency": currency, "direction": direction}


@pytest.mark.parametrize("answer, names", [
    (debt_return(currency="EUR"), ["Азиз"]),
    (debt_return(direction="other"), ["Азиз"]),
    (debt_return(amount=0), ["Азиз"]),
    (debt_return(amount=-5), ["Азиз"]),
    (debt_return(amount=12.345), ["Азиз"]),
    (debt_return(amount=parser._MAX_AMOUNT + 1), ["Азиз"]),
    (debt_return(amount=True), ["Азиз"]),
    (debt_return(amount="50000"), ["Азиз"]),
    (debt_return(amount=float("nan")), ["Азиз"]),
    (debt_return(person="Камола"), ["Азиз"]),
    (debt_return(person=None), ["Азиз"]),
    (debt_return(), ["Азиз", "АЗИЗ "]),
    (debt_return(), []),
], ids=["EUR", "direction", "zero", "negative", "three-digits", "over-limit", "bool", "string", "nan",
        "not-in-list", "no-name", "two-matches", "no-names"])
async def test_bad_debt_return_is_unknown(monkeypatch, answer, names):
    model_answer(monkeypatch, answer)

    assert await parser.parse_text("Азиз вернул", names=names) == REFUSED


async def test_vision_validation_never_returns_debt_return():
    assert parser._validate_parsed(debt_return(person="Азиз")) == REFUSED


# --- Обработчики: до C5 возврат — как нераспознанное, в базе ничего не меняется ------------------------------

def text_message(user: int = SCENARIO_USER) -> MagicMock:
    message = MagicMock()
    message.text = "Азиз 50 000 вернул"
    message.from_user.id = user
    message.chat.do = AsyncMock()
    message.answer = AsyncMock()
    return message


async def send(monkeypatch, voice: bool, user: int = SCENARIO_USER) -> tuple[MagicMock, FSMContext]:
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user, user_id=user))
    if voice:
        monkeypatch.setattr(settings, "yandex_stt_api_key", "test-key")
        monkeypatch.setattr(bot_voice, "_stt", AsyncMock(return_value="Азиз 50 000 вернул"))
        message = voice_message()
        message.from_user.id = user
        await bot_voice.handle_voice_message(message, state)
    else:
        message = text_message(user)
        await bot_transactions.handle_text_message(message, state)
    return message, state


@pytest.mark.parametrize("voice", [False, True], ids=["text", "voice"])
async def test_debt_return_answered_as_unknown_until_c5(bot_db, fresh_engine, scenario_sessions, monkeypatch,
                                                        caplog, voice):
    caplog.set_level(logging.DEBUG)
    await give(scenario_sessions, "Азиз")
    before = await fetch(fresh_engine, "SELECT id FROM transactions")
    create = model_answer(monkeypatch, debt_return())

    message, state = await send(monkeypatch, voice)

    assert "Азиз" in create.call_args.kwargs["system"]  # имя дошло до модели, ответ — debt_return
    assert "Не смог" in message.answer.call_args.args[0]
    assert "reply_markup" not in message.answer.call_args.kwargs
    assert await state.get_state() is None
    assert await fetch(fresh_engine, "SELECT id FROM transactions") == before
    async with scenario_sessions() as session:
        assert await service.debt_totals(session, user_id=SCENARIO_USER, person_name="Азиз") \
            == {("they_owe", "UZS"): Decimal("200000.00")}
    await assert_one_truth(fresh_engine)
    assert "Азиз" not in caplog.text


@pytest.mark.parametrize("voice", [False, True], ids=["text", "voice"])
async def test_handlers_pass_only_own_open_debt_names(bot_db, scenario_sessions, monkeypatch, voice):
    await give(scenario_sessions, "Азиз")
    await give(scenario_sessions, "Дилшод", "25", "USD", direction="i_owe")
    await give(scenario_sessions, "Камола", "100")
    async with scenario_sessions() as session:  # долг Камолы закрыт — её имени в списке нет
        await service.repay_debts(session, user_id=SCENARIO_USER, direction="they_owe", person_name="Камола",
                                  amount=Decimal("100"), currency="UZS")
    await give(scenario_sessions, "Бобур", user=OTHER_USER)
    parse = AsyncMock(return_value={"type": "unknown"})
    monkeypatch.setattr(bot_voice if voice else bot_transactions, "parse_text", parse)

    await send(monkeypatch, voice)

    assert parse.call_args.kwargs["names"] == ["Азиз", "Дилшод"]
