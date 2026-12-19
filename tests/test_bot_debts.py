"""Долги в боте. C1: долг из ИИ-разбора пишется сервисом долгов одной транзакцией; голос, фото или стикер
вместо суммы не роняют обработчик. C2: «Приход» и «Расход» в карточке человека — сумма текстом, валюта кнопкой,
запись сервисом долгов. Обработчики зовутся напрямую, на тестовой базе (bot_db)."""
import asyncio
import json
from decimal import Decimal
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
from db.models import User
from test_debt_service import USER, add_old_debt, assert_one_truth, database, fetch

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
async def test_amount_not_text_keeps_waiting(bot_db, handler, waiting, kind):  # язык ответа — из users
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


# --- C2: «Приход» и «Расход» в карточке человека — сумма текстом, валюта кнопкой, запись сервисом долгов ------

def person_state(user: int = SCENARIO_USER) -> FSMContext:
    """Пустое состояние разговора с ботом одного пользователя."""
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user, user_id=user))


async def open_side(side: str, person: str = "Сардор", user: int = SCENARIO_USER) -> FSMContext:
    state = person_state(user=user)
    await state.set_state(PersonDebt.waiting_income_amount if side == "income" else PersonDebt.waiting_expense_amount)
    await state.set_data({"person_name": person})
    return state


def typed(text: str, user: int = SCENARIO_USER) -> MagicMock:
    message = MagicMock()
    message.text = text
    message.from_user.id = user
    message.answer = AsyncMock()
    return message


def pressed(data: str, user: int = SCENARIO_USER) -> MagicMock:
    callback = MagicMock()
    callback.data = data
    callback.from_user.id = user
    callback.message.edit_text = AsyncMock()
    callback.message.answer = AsyncMock()
    callback.answer = AsyncMock()
    return callback


def amount_handler(side: str):
    return bot_debts.handle_person_income if side == "income" else bot_debts.handle_person_expense


def buttons(message: MagicMock) -> list[tuple[str, str]]:
    markup = message.answer.call_args.kwargs["reply_markup"]
    return [(b.text, b.callback_data) for row in markup.inline_keyboard for b in row]


def said(callback: MagicMock) -> str:
    """Всё, что бот ответил на нажатие: правка сообщения и новые сообщения."""
    calls = callback.message.edit_text.call_args_list + callback.message.answer.call_args_list
    return "\n".join(call.args[0] for call in calls)


async def give(sessions, direction: str, amount: str, currency: str, person: str = "Сардор") -> None:
    async with sessions() as session:
        await service.issue_debt(session, user_id=SCENARIO_USER, direction=direction, person_name=person,
                                 amount=Decimal(amount), currency=currency)


async def act(side: str, amount: str, currency: str, person: str = "Сардор",
              user: int = SCENARIO_USER) -> tuple[FSMContext, MagicMock, MagicMock]:
    """«Приход» или «Расход»: сумма текстом, затем кнопка валюты."""
    state = await open_side(side, person, user)
    message = typed(amount, user)
    await amount_handler(side)(message, state)
    callback = pressed(f"pdebt:cur:{currency}", user)
    await bot_debts.handle_person_debt_callback(callback, state)
    return state, message, callback


async def open_debts(engine) -> list[tuple]:
    return [(d, str(a), str(p), c, s) for d, a, p, c, s in await fetch(
        engine, "SELECT direction, amount, paid_amount, currency, status FROM debts ORDER BY id")]


async def test_income_repays_part(bot_db, fresh_engine, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100000", "UZS")

    state, _, callback = await act("income", "30 000", "UZS")

    assert "70,000 UZS" in said(callback)
    assert "30,000 UZS" in said(callback)
    assert await open_debts(fresh_engine) == [("they_owe", "100000.00", "30000.00", "UZS", "partial")]
    assert await state.get_state() is None
    await assert_one_truth(fresh_engine)


async def test_income_over_remainder_refused_by_service(bot_db, fresh_engine, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100000", "UZS")
    before = await database(fresh_engine)

    state, _, callback = await act("income", "150000", "UZS")

    assert "Возврат больше остатка: осталось 100000.00 UZS" in said(callback)
    assert await database(fresh_engine) == before
    assert await state.get_state() == PersonDebt.waiting_currency.state
    assert (await state.get_data())["amount"] == "150000"
    await assert_one_truth(fresh_engine)


async def test_income_without_debt_issues_i_owe(bot_db, fresh_engine):
    state, _, callback = await act("income", "50 000", "UZS")

    assert "50,000 UZS" in said(callback)
    assert await open_debts(fresh_engine) == [("i_owe", "50000.00", "0.00", "UZS", "active")]
    assert await state.get_state() is None
    await assert_one_truth(fresh_engine)


async def test_expense_closes_i_owe(bot_db, fresh_engine, scenario_sessions):
    await give(scenario_sessions, "i_owe", "12.50", "USD")

    _, _, callback = await act("expense", "12,5", "USD")

    assert "12.50 USD" in said(callback)
    assert "закрыт" in said(callback)
    assert await open_debts(fresh_engine) == [("i_owe", "12.50", "12.50", "USD", "closed")]
    await assert_one_truth(fresh_engine)


async def test_expense_without_debt_issues_they_owe(bot_db, fresh_engine):
    _, _, callback = await act("expense", "12.50", "USD")

    assert "12.50 USD" in said(callback)
    assert await open_debts(fresh_engine) == [("they_owe", "12.50", "0.00", "USD", "active")]
    await assert_one_truth(fresh_engine)


async def test_income_other_currency_leaves_debt_untouched(bot_db, fresh_engine, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100", "USD")

    _, _, callback = await act("income", "50000", "UZS")

    assert await open_debts(fresh_engine) == [("they_owe", "100.00", "0.00", "USD", "active"),
                                              ("i_owe", "50000.00", "0.00", "UZS", "active")]
    assert "USD" in said(callback) and "не тронут" in said(callback)
    await assert_one_truth(fresh_engine)


async def test_currency_buttons_debt_currency_first(bot_db, fresh_engine, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100", "USD")
    state = await open_side("income")
    message = typed("10")

    await bot_debts.handle_person_income(message, state)

    assert [data for _, data in buttons(message)] == ["pdebt:cur:USD", "pdebt:cur:UZS", "pdebt:cur:RUB",
                                                      "pdebt:cancel"]
    assert await state.get_state() == PersonDebt.waiting_currency.state
    assert await state.get_data() == {"person_name": "Сардор", "side": "income", "amount": "10"}


@pytest.mark.parametrize("side", ["income", "expense"])
@pytest.mark.parametrize("text, amount", [("12,5", "12.5"), ("12.50", "12.50"), ("50 000", "50000"),
                                          ("12,50", "12.50"), ("50,000", "50000")])
async def test_amount_accepted(bot_db, fresh_engine, side, text, amount):
    state = await open_side(side)

    await amount_handler(side)(typed(text), state)

    assert await state.get_state() == PersonDebt.waiting_currency.state
    assert (await state.get_data())["amount"] == amount


@pytest.mark.parametrize("side", ["income", "expense"])
@pytest.mark.parametrize("text", ["1e3", "abc", "0", "-5", "NaN", "1.005", "Infinity", "12,50,0",
                                  "0,500", "1234,567"])  # запятая тысяч — только после 1–3 цифр без ведущего нуля
async def test_amount_refused_keeps_waiting(bot_db, fresh_engine, side, text):
    state = await open_side(side)
    waiting = await state.get_state()
    message = typed(text)

    await amount_handler(side)(message, state)

    assert "Введи" in message.answer.call_args.args[0]
    assert await state.get_state() == waiting
    assert await state.get_data() == {"person_name": "Сардор"}
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


@pytest.mark.parametrize("side", ["income", "expense"])
@pytest.mark.parametrize("step", ["amount", "currency"])
async def test_cancel_on_each_step(bot_db, fresh_engine, side, step):
    state = await open_side(side)
    if step == "currency":
        await amount_handler(side)(typed("100"), state)
    callback = pressed("pdebt:cancel")

    await bot_debts.handle_person_debt_callback(callback, state)

    assert "Отмен" in said(callback)
    assert await state.get_state() is None
    assert await state.get_data() == {}
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


async def test_currency_press_without_state_asks_to_restart(bot_db, fresh_engine):
    callback = pressed("pdebt:cur:UZS")

    await bot_debts.handle_person_debt_callback(callback, person_state())

    assert "заново" in said(callback)
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


async def test_currency_press_on_amount_step_asks_to_restart(bot_db, fresh_engine):
    # старая клавиатура валют, а человек уже начал новый «Приход» — старую сумму не пишем
    state = await open_side("income")
    await state.update_data(side="expense", amount="100")
    callback = pressed("pdebt:cur:UZS")

    await bot_debts.handle_person_debt_callback(callback, state)

    assert "заново" in said(callback)
    assert await database(fresh_engine) == {"debts": [], "transactions": [], "debt_links": []}


async def test_old_currency_button_shown(bot_db, fresh_engine, scenario_sessions):
    await add_old_debt(scenario_sessions, "EUR", Decimal("100"))
    state = await open_side("income", user=USER)
    message = typed("30", USER)

    await bot_debts.handle_person_income(message, state)

    assert [data for _, data in buttons(message)][0] == "pdebt:cur:EUR"


async def test_old_currency_repaid(bot_db, fresh_engine, scenario_sessions):
    # возврат в старой валюте до конца: кнопка EUR есть, остаток уменьшился, «одна правда» цела
    await add_old_debt(scenario_sessions, "EUR", Decimal("100"))

    _, message, callback = await act("income", "30", "EUR", user=USER)

    assert [data for _, data in buttons(message)][0] == "pdebt:cur:EUR"
    assert "70 EUR" in said(callback)
    assert await open_debts(fresh_engine) == [("they_owe", "100.00", "30.00", "EUR", "partial")]
    await assert_one_truth(fresh_engine)


@pytest.mark.parametrize("side, debt, after", [
    ("expense", None, [("they_owe", "100.00", "0.00", "UZS", "active")]),
    ("income", "100", [("they_owe", "100.00", "30.00", "UZS", "partial")]),
])
async def test_double_currency_press_writes_once(bot_db, fresh_engine, scenario_sessions, side, debt, after):
    # бот разбирает обновления параллельно: два быстрых нажатия на одну кнопку валюты — одна запись
    if debt:
        await give(scenario_sessions, "they_owe", debt, "UZS")
    amount = "30" if debt else "100"
    state = await open_side(side)
    await amount_handler(side)(typed(amount), state)
    first, second = pressed("pdebt:cur:UZS"), pressed("pdebt:cur:UZS")

    await asyncio.gather(bot_debts.handle_person_debt_callback(first, state),
                         bot_debts.handle_person_debt_callback(second, state))

    assert await open_debts(fresh_engine) == after
    assert "Записано" in said(first) and "Записано" not in said(second)
    assert await state.get_state() is None
    await assert_one_truth(fresh_engine)


@pytest.mark.parametrize("kind", ["text", "voice"])
async def test_message_on_currency_step_asks_for_button(bot_db, fresh_engine, scenario_sessions, kind):
    # текст или голос на шаге валюты не уходят в разбор ИИ: бот просит кнопку, шаг и сумма те же
    await give(scenario_sessions, "they_owe", "100", "USD")
    state = await open_side("income")
    await bot_debts.handle_person_income(typed("10"), state)
    message = typed("USD" if kind == "text" else None)

    await bot_debts.handle_currency_step_message(message, state)

    assert "кнопкой" in message.answer.call_args.args[0]
    assert [data for _, data in buttons(message)] == ["pdebt:cur:USD", "pdebt:cur:UZS", "pdebt:cur:RUB",
                                                      "pdebt:cancel"]
    assert await state.get_state() == PersonDebt.waiting_currency.state
    assert await state.get_data() == {"person_name": "Сардор", "side": "income", "amount": "10"}
    assert len(await open_debts(fresh_engine)) == 1



# --- C3: /debts и карточка человека читают list_people и person_history; суммы — format_amount -------------

async def show_list(state: FSMContext) -> MagicMock:
    """/debts: список людей; номера кнопок — в данных состояния."""
    message = typed("/debts")
    await bot_debts.cmd_debts(message, state)
    return message


def list_text(message: MagicMock) -> str:
    return message.answer.call_args.args[0]


async def open_card(state: FSMContext, idx: int) -> str:
    """Кнопка человека из последнего показанного списка: номер и метка этого списка."""
    callback = pressed(f"person:view:{idx}:{(await state.get_data())['ver']}")
    await bot_debts.handle_person_callback(callback, state)
    return said(callback)


def card_index(message: MagicMock, name: str) -> int:
    return next(int(data.split(":")[2]) for text, data in buttons(message) if name in text)


async def test_debts_totals_one_line_per_currency(bot_db, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100000", "UZS")
    await give(scenario_sessions, "they_owe", "50", "USD", person="Азиз")

    text = list_text(await show_list(person_state()))

    assert [line for line in text.splitlines() if "Мне должны" in line] == \
        ["📥 Мне должны: <b>100,000 UZS</b>", "📥 Мне должны: <b>50 USD</b>"]
    assert "сум" not in text and "100,050" not in text


async def test_fraction_shown_in_list_and_card(bot_db, scenario_sessions):
    await give(scenario_sessions, "they_owe", "12.50", "USD")
    state = person_state()

    message = await show_list(state)

    assert "12.50 USD" in list_text(message)
    assert "12.50 USD" in buttons(message)[0][0]
    assert "12.50 USD" in await open_card(state, 0)


async def test_card_opens_for_i_owe_only_and_without_debt(bot_db, scenario_sessions):
    await give(scenario_sessions, "i_owe", "100", "USD")
    await give(scenario_sessions, "they_owe", "100", "UZS", person="Ольга")
    async with scenario_sessions() as session:
        await service.repay_debts(session, user_id=SCENARIO_USER, direction="they_owe", person_name="Ольга",
                                  amount=Decimal("100"), currency="UZS")
    state = person_state()
    message = await show_list(state)

    i_owe = await open_card(state, card_index(message, "Сардор"))
    no_debt = await open_card(state, card_index(message, "Ольга"))

    assert "Я должен: <b>100 USD</b>" in i_owe
    assert "Долгов нет" in no_debt and "100 UZS" in no_debt  # остатка нет, операции видны


async def test_button_opens_person_from_shown_list(bot_db, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100", "USD")
    state = person_state()
    await show_list(state)
    await give(scenario_sessions, "they_owe", "5", "USD", person="Азиз")  # по алфавиту встаёт первым

    assert "Сардор" in await open_card(state, 0)


async def test_button_without_saved_list_asks_to_reopen(bot_db, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100", "USD")
    callback = pressed("person:view:0")

    await bot_debts.handle_person_callback(callback, person_state())

    assert "/debts заново" in callback.answer.call_args.args[0]
    callback.message.edit_text.assert_not_called()


async def test_name_escaped_in_list_and_card(bot_db, scenario_sessions):
    await give(scenario_sessions, "they_owe", "100", "USD", person="<b>&")
    state = person_state()

    message = await show_list(state)
    card = await open_card(state, 0)

    assert "<b>&" not in list_text(message)
    assert buttons(message)[0][0].startswith("📥 <b>&")  # текст кнопки Telegram не разбирает как HTML
    assert "👤 <b>&lt;b&gt;&amp;</b>" in card and "<b><b>" not in card and "<b>&</b>" not in card


async def test_uz_texts_from_dictionary(bot_db, scenario_sessions):
    async with scenario_sessions() as session:
        session.add(User(telegram_id=SCENARIO_USER, lang="uz"))
        await session.commit()
    await give(scenario_sessions, "they_owe", "100", "USD")
    uz = bot_debts._T["uz"]
    state = person_state()

    text = list_text(await show_list(state))
    card = await open_card(state, 0)

    assert uz["title"] in text and uz["they_owe"] in text and uz["choose"] in text
    assert uz["they_owe"] in card and uz["history"] in card
    assert "Мне должны" not in text + card


@pytest.mark.parametrize("step", [PersonDebt.waiting_income_amount, PersonDebt.waiting_expense_amount,
                                  PersonDebt.waiting_currency])
@pytest.mark.parametrize("button", ["🏦 Кредиты", "📋 История"])
async def test_menu_button_on_debt_step_not_taken(step, button):
    # кнопки меню на шагах суммы и валюты уходят своим обработчикам, а не в шаги долгов
    async def taken(text: str) -> list[str]:
        return [handler.callback.__name__ for handler in bot_debts.router.message.handlers
                if (await handler.check(typed(text), raw_state=step.state, bot=MagicMock()))[0]]

    assert await taken(button) == []
    assert await taken("100") != []  # сумма или текст на шаге — по-прежнему шагу долгов


def markup_data(mock: AsyncMock) -> list[str]:
    """callback_data кнопок последнего ответа или правки."""
    markup = mock.call_args.kwargs["reply_markup"]
    return [b.callback_data for row in markup.inline_keyboard for b in row]


async def test_old_message_button_after_new_list_asks_to_reopen(bot_db, scenario_sessions):
    # карточка открыта, затем /debts с другим составом: кнопки старого сообщения не открывают другого человека
    await give(scenario_sessions, "they_owe", "100", "USD")
    state = person_state()
    old_list = markup_data((await show_list(state)).answer)
    card = pressed(old_list[0])
    await bot_debts.handle_person_callback(card, state)
    old_income = next(data for data in markup_data(card.message.edit_text) if data.startswith("person:income:"))
    await give(scenario_sessions, "they_owe", "5", "USD", person="Азиз")  # по алфавиту встаёт первым
    await show_list(state)

    for data in (old_income, old_list[0]):
        callback = pressed(data)
        await bot_debts.handle_person_callback(callback, state)

        assert "/debts заново" in callback.answer.call_args.args[0]
        callback.message.edit_text.assert_not_called()
    assert await state.get_state() is None


async def uz_user(sessions) -> dict:
    async with sessions() as session:
        session.add(User(telegram_id=SCENARIO_USER, lang="uz"))
        await session.commit()
    return bot_debts._T["uz"]


@pytest.mark.parametrize("side, written", [("income", "issued_income"), ("expense", "issued_expense")])
async def test_uz_income_expense_steps_from_dictionary(bot_db, scenario_sessions, side, written):
    uz = await uz_user(scenario_sessions)
    state = person_state()
    await give(scenario_sessions, "they_owe", "100", "USD")
    await show_list(state)
    start = pressed(f"person:{side}:0:{(await state.get_data())['ver']}")
    await bot_debts.handle_person_callback(start, state)
    wrong, right = typed("abc"), typed("10")
    await amount_handler(side)(wrong, state)
    await amount_handler(side)(right, state)
    nudge = typed("что-то")
    await bot_debts.handle_currency_step_message(nudge, state)
    callback = pressed("pdebt:cur:UZS")
    await bot_debts.handle_person_debt_callback(callback, state)

    step = said(start)
    assert uz[f"step_{side}"].format(name="Сардор") == step
    assert wrong.answer.call_args.args[0] == uz["amount_bad"]
    assert right.answer.call_args.args[0] == uz["pick_currency"].format(amount="10")
    assert (uz["cancel"], "pdebt:cancel") in buttons(right)
    assert nudge.answer.call_args.args[0] == uz["currency_button"]
    assert said(callback).startswith(uz[written].split("{")[0])
    assert "Записано" not in said(callback) and "Введи" not in step


async def test_uz_cancel_and_stale_from_dictionary(bot_db, scenario_sessions):
    uz = await uz_user(scenario_sessions)
    state = await open_side("income")
    cancel, stale = pressed("pdebt:cancel"), pressed("pdebt:cur:UZS")

    await bot_debts.handle_person_debt_callback(cancel, state)
    await bot_debts.handle_person_debt_callback(stale, state)

    assert said(cancel) == uz["cancelled"]
    assert said(stale) == uz["stale"]


@pytest.mark.parametrize("side, other, codes, line", [
    ("income", "they_owe", ["USD"],
     "\nℹ️ Сардор menga USD valyutasida qarzdor — bu qarzga tegilmadi: valyutalar qo'shilmaydi"),
    ("income", "they_owe", ["USD", "RUB"],
     "\nℹ️ Сардор menga RUB, USD valyutasida qarzdor — bu qarzga tegilmadi: valyutalar qo'shilmaydi"),
    ("expense", "i_owe", ["USD"],
     "\nℹ️ Men Сардор oldida USD valyutasida qarzdorman — bu qarzga tegilmadi: valyutalar qo'shilmaydi"),
    ("expense", "i_owe", ["USD", "RUB"],
     "\nℹ️ Men Сардор oldida RUB, USD valyutasida qarzdorman — bu qarzga tegilmadi: valyutalar qo'shilmaydi"),
], ids=["income-one", "income-two", "expense-one", "expense-two"])
async def test_uz_untouched_debt_line(bot_db, scenario_sessions, side, other, codes, line):
    # строки № 28 и 29 листа узбекских строк: «valyutasida» вместо отдельного «da» после кода валюты (выбор 19.12)
    await uz_user(scenario_sessions)
    for code in codes:
        await give(scenario_sessions, other, "100", code)

    _, _, callback = await act(side, "50000", "UZS")

    assert said(callback).endswith(line)
