"""C4 и C5: ИИ-разбор узнаёт возврат долга (тип debt_return), бот показывает карточку возврата и по «✅ Записать»
пишет возврат сервисом долгов. Модель видит только имена людей с открытыми долгами пользователя и коды валют; её
ответ проверяется в Python. Ответ модели подменён (parser.client.messages.create), база — тестовая (bot_db)."""
import json
import logging
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import debts as bot_debts
from bot.handlers import transactions as bot_transactions
from bot.handlers import voice as bot_voice
from bot.states.transaction import TransactionConfirm
from config.settings import settings
from conftest import SCENARIO_USER
from core.ai import parser
from core.services import debts as service
from db.models import User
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
    (debt_return(person="Камола", currency="EUR"), ["Азиз"]),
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
], ids=["EUR-not-in-list", "direction", "zero", "negative", "three-digits", "over-limit", "bool", "string", "nan",
        "not-in-list", "no-name", "two-matches", "no-names"])
async def test_bad_debt_return_is_unknown(monkeypatch, answer, names):
    model_answer(monkeypatch, answer)

    assert await parser.parse_text("Азиз вернул", names=names) == REFUSED


@pytest.mark.parametrize("currency", ["EUR", "uzs", None, 840])
async def test_currency_outside_list_is_refusal_by_currency(monkeypatch, currency):
    """Имя, сумма и направление верны, валюта не из списка — debt_return с признаком отказа, без кода модели."""
    model_answer(monkeypatch, debt_return(currency=currency))

    parsed = await parser.parse_text("Азиз вернул", names=["Азиз"])

    assert parsed == {"type": "debt_return", "person_name": "Азиз", "amount": "50000", "direction": "they_owe",
                      "currency_refused": True}


async def test_vision_validation_never_returns_debt_return():
    assert parser._validate_parsed(debt_return(person="Азиз")) == REFUSED


# --- Обработчики: карточка возврата и запись сервисом долгов ---------------------------------------------------

SAVE = "✅ Записать"


def text_message(user: int = SCENARIO_USER) -> MagicMock:
    message = MagicMock()
    message.text = "Азиз 50 000 вернул"
    message.from_user.id = user
    message.chat.do = AsyncMock()
    message.answer = AsyncMock()
    return message


async def send(monkeypatch, voice: bool, user: int = SCENARIO_USER, state: FSMContext | None = None):
    state = state or FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user, user_id=user))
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


def card(message: MagicMock) -> tuple[str, list[str]]:
    """Последний ответ бота: текст и подписи кнопок (нет клавиатуры — пустой список)."""
    call = message.answer.call_args
    markup = call.kwargs.get("reply_markup")
    return call.args[0], [button.text for row in getattr(markup, "inline_keyboard", []) for button in row]


def press(message: MagicMock, label: str, user: int = SCENARIO_USER) -> MagicMock:
    """Нажатие кнопки label последнего ответа; ответ на нажатие — в callback.message.edit_text."""
    markup = message.answer.call_args.kwargs["reply_markup"]
    callback = MagicMock()
    callback.data = next(b.callback_data for row in markup.inline_keyboard for b in row if b.text == label)
    callback.from_user.id = user
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()
    return callback


async def operations(engine) -> list:
    return await fetch(engine, "SELECT id FROM transactions ORDER BY id")


async def left(sessions, person: str = "Азиз") -> dict:
    async with sessions() as session:
        return await service.debt_totals(session, user_id=SCENARIO_USER, person_name=person)


@pytest.mark.parametrize("voice", [False, True], ids=["text", "voice"])
async def test_card_shows_return_and_base_untouched(bot_db, fresh_engine, scenario_sessions, monkeypatch, caplog,
                                                    voice):
    caplog.set_level(logging.DEBUG)
    await give(scenario_sessions, "Азиз")
    before = await operations(fresh_engine)
    create = model_answer(monkeypatch, debt_return())

    message, state = await send(monkeypatch, voice)

    assert "Азиз" in create.call_args.kwargs["system"]
    text, buttons = card(message)
    assert "Азиз" in text and "50,000 UZS" in text and "200,000 UZS → 150,000 UZS" in text
    assert SAVE in buttons
    assert await state.get_state() == "TransactionConfirm:waiting_confirm"
    assert await operations(fresh_engine) == before
    assert await left(scenario_sessions) == {("they_owe", "UZS"): Decimal("200000.00")}
    assert "Азиз" not in caplog.text


async def test_voice_card_same_as_text(bot_db, scenario_sessions, monkeypatch):
    await give(scenario_sessions, "Азиз")
    model_answer(monkeypatch, debt_return())

    by_text, _ = await send(monkeypatch, voice=False)
    by_voice, _ = await send(monkeypatch, voice=True)

    assert card(by_voice) == card(by_text)


async def test_save_writes_return_everywhere(api, bot_db, fresh_engine, scenario_sessions, monkeypatch):
    await give(scenario_sessions, "Азиз")
    income_before = (await api.get("/api/dashboard/")).json()["summary"]["income"]
    model_answer(monkeypatch, debt_return())
    message, state = await send(monkeypatch, voice=False)

    callback = press(message, SAVE)
    await bot_transactions.handle_confirm(callback, state)

    assert "150,000 UZS" in callback.message.edit_text.call_args.args[0]
    assert await left(scenario_sessions) == {("they_owe", "UZS"): Decimal("150000.00")}
    debts_message = text_message()
    await bot_debts.cmd_debts(debts_message)
    assert "Мне должны: <b>150,000 UZS</b>" in debts_message.answer.call_args.args[0]
    persons = (await api.get("/api/debts/persons")).json()
    assert [(p["person_name"], p["they_owe"]) for p in persons] == [("Азиз", {"UZS": 150000})]
    assert (await api.get("/api/dashboard/")).json()["summary"]["income"] == income_before
    await assert_one_truth(fresh_engine)


async def test_second_save_writes_once_and_cancel_writes_nothing(bot_db, fresh_engine, scenario_sessions,
                                                                 monkeypatch):
    await give(scenario_sessions, "Азиз")
    model_answer(monkeypatch, debt_return())
    message, state = await send(monkeypatch, voice=False)
    callback = press(message, SAVE)

    await bot_transactions.handle_confirm(callback, state)
    await bot_transactions.handle_confirm(callback, state)

    repayments = await fetch(fresh_engine, "SELECT count(*) FROM debt_links WHERE role = 'repayment'")
    assert repayments == [(1,)]
    assert await left(scenario_sessions) == {("they_owe", "UZS"): Decimal("150000.00")}

    before = await operations(fresh_engine)
    message, state = await send(monkeypatch, voice=False)
    await bot_transactions.handle_confirm(press(message, "❌ Отмена"), state)
    assert await operations(fresh_engine) == before
    assert await state.get_state() is None
    await assert_one_truth(fresh_engine)


@pytest.mark.parametrize("answer, expected", [
    (debt_return(direction="i_owe"), "не должен"),
    (debt_return(amount=250000), "больше остатка"),
    (debt_return(currency="EUR"), "UZS, USD, RUB"),
], ids=["no-debt", "over-remainder", "currency"])
@pytest.mark.parametrize("voice", [False, True], ids=["text", "voice"])
async def test_refusal_card_without_save(bot_db, fresh_engine, scenario_sessions, monkeypatch, answer, expected,
                                         voice):
    await give(scenario_sessions, "Азиз")
    before = await operations(fresh_engine)
    model_answer(monkeypatch, answer)

    message, state = await send(monkeypatch, voice)

    text, buttons = card(message)
    assert expected in text and "EUR" not in text
    assert SAVE not in buttons
    assert await state.get_state() is None
    assert await operations(fresh_engine) == before


async def test_uz_card_and_answer(bot_db, scenario_sessions, monkeypatch):
    async with scenario_sessions() as session:
        session.add(User(telegram_id=SCENARIO_USER, lang="uz"))
        await session.commit()
    await give(scenario_sessions, "Азиз")
    uz = bot_debts._T["uz"]
    model_answer(monkeypatch, debt_return())
    message, state = await send(monkeypatch, voice=False)

    text, _ = card(message)
    assert uz["ret_they_owe"].split("{")[0] in text and "Qoldiq" in text

    callback = press(message, SAVE)
    await bot_transactions.handle_confirm(callback, state)
    assert "Yozildi" in callback.message.edit_text.call_args.args[0]
    assert "Qoldiq: <b>150,000 UZS</b>" in callback.message.edit_text.call_args.args[0]


@pytest.mark.parametrize("paid, written, remainder", [
    ("100000", True, "50000.00"),  # остаток 100 000 — 50 000 пишется по свежему остатку
    ("180000", False, "20000.00"),  # остаток 20 000 — сервис отказывает, база прежняя
], ids=["fresh-remainder", "refused"])
async def test_remainder_changed_after_card(bot_db, fresh_engine, scenario_sessions, monkeypatch, paid, written,
                                            remainder):
    await give(scenario_sessions, "Азиз")
    model_answer(monkeypatch, debt_return())
    message, state = await send(monkeypatch, voice=False)
    async with scenario_sessions() as session:  # другим путём, пока карточка на экране
        await service.repay_debts(session, user_id=SCENARIO_USER, direction="they_owe", person_name="Азиз",
                                  amount=Decimal(paid), currency="UZS")
    before = await operations(fresh_engine)

    callback = press(message, SAVE)
    await bot_transactions.handle_confirm(callback, state)

    answer = callback.message.edit_text.call_args.args[0]
    assert ("Записано" in answer) == written and ("не записан" in answer) != written
    assert len(await operations(fresh_engine)) == len(before) + written
    assert await left(scenario_sessions) == {("they_owe", "UZS"): Decimal(remainder)}
    await assert_one_truth(fresh_engine)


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


# --- C7: сумма без «.0» и экспоненты, отказ по-русски, не текст при правке --------------------------------------

@pytest.mark.parametrize("raw, amount, shown", [("50000.0", "50000", "50,000 UZS"), ("1e3", "1000", "1,000 UZS")])
async def test_float_amount_has_no_dot_zero_or_exponent(bot_db, scenario_sessions, monkeypatch, raw, amount, shown):
    """Модель вернула сумму числом с точкой или экспонентой: в разборе, в состоянии диалога, в карточке и в ответе
    после записи — целая строка, без «.0» и «e»."""
    await give(scenario_sessions, "Азиз")
    answer = ('{"type": "debt_return", "person_name": "Азиз", "amount": %s, "currency": "UZS", '
              '"direction": "they_owe"}' % raw)
    monkeypatch.setattr(parser.client.messages, "create",
                        AsyncMock(return_value=SimpleNamespace(content=[SimpleNamespace(text=answer)])))

    message, state = await send(monkeypatch, voice=False)
    saved_in_state = (await state.get_data())["parsed"]["amount"]
    text, _ = card(message)
    callback = press(message, SAVE)
    await bot_transactions.handle_confirm(callback, state)
    answer_text = callback.message.edit_text.call_args.args[0]

    assert saved_in_state == amount
    assert shown in text and shown in answer_text
    assert await left(scenario_sessions) == {("they_owe", "UZS"): Decimal("200000") - Decimal(amount)}


async def test_ru_refusal_card_says_cannot_record(bot_db, scenario_sessions, monkeypatch):
    await give(scenario_sessions, "Азиз")
    model_answer(monkeypatch, debt_return(amount=300000))  # больше остатка — карточка отказа с причиной

    message, _ = await send(monkeypatch, voice=False)

    assert card(message)[0].startswith("❌ Возврат нельзя записать: ")


@pytest.mark.parametrize("kind", ["sticker", "photo"])
async def test_not_text_while_editing_keeps_state(bot_db, monkeypatch, kind):
    """После «✏️ Изменить» пришёл стикер или фото: обработчик правки его не берёт и не падает, состояние правки
    и разбор остаются — следующий текст разберётся как правка."""
    parse = AsyncMock()
    monkeypatch.setattr(bot_transactions, "parse_text", parse)
    state = FSMContext(storage=MemoryStorage(),
                       key=StorageKey(bot_id=1, chat_id=SCENARIO_USER, user_id=SCENARIO_USER))
    await state.set_state(TransactionConfirm.editing_field)
    await state.update_data(parsed=debt_return())
    message = text_message()
    message.text = None
    setattr(message, kind, [MagicMock()])

    result = await bot_transactions.router.message.trigger(message, state=state, raw_state=await state.get_state(),
                                                           bot=MagicMock())

    assert result is UNHANDLED
    parse.assert_not_awaited()
    assert await state.get_state() == TransactionConfirm.editing_field.state
    assert (await state.get_data())["parsed"] == debt_return()
