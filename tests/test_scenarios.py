"""Сценарии пилота С1–С5 (docs/PRD.md, раздел 4) на нынешнем коде каналов: API Mini App и обработчики бота
пишут и читают настоящую тестовую базу; подменены только проверка initData, распознавание речи и ИИ-разбор.

Красный сценарий помечен xfail(strict=True) с номером и причиной: шаг, который его чинит, снимает
пометку. Замер «сейчас» — docs/metric-before.md. Итоги всех экранов приводятся к одному виду:
{"they_owe": {валюта: сумма}, "i_owe": {валюта: сумма}}.
"""
import re
from datetime import timedelta
from decimal import Decimal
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
from core.utils.tz import now_tashkent
from fakes import voice_message

pytestmark = pytest.mark.anyio

OTHER_USER = 700000201  # второй вымышленный пользователь: в С2 у бота свои данные, отдельно от Mini App


def totals(they_owe: dict, i_owe: dict) -> dict:
    """Итоги в одном виде для всех экранов; нулевые суммы экраны не показывают — отбрасываем."""
    return {"they_owe": {cur: v for cur, v in they_owe.items() if v},
            "i_owe": {cur: v for cur, v in i_owe.items() if v}}


# --- Mini App: те же запросы, что шлют его экраны ------------------------------------------------------------

async def add_tx(api, action: str, person: str, amount, currency: str = "UZS") -> None:
    """Долговая операция экрана «Долги»: POST /api/debts/add_tx."""
    response = await api.post("/api/debts/add_tx", json={
        "person_name": person, "action": action, "amount": amount, "currency": currency})
    assert response.status_code == 200, response.text


async def add_operation(api, kind: str, amount, category: str) -> None:
    """Обычный доход или расход: POST /api/transactions/."""
    response = await api.post("/api/transactions/", json={"type": kind, "amount": amount, "category": category})
    assert response.status_code == 200, response.text


async def tab_people(api) -> list[dict]:
    """Вкладка «Долги»: GET /api/debts/persons."""
    response = await api.get("/api/debts/persons")
    assert response.status_code == 200, response.text
    return response.json()


def tab_totals(people: list[dict]) -> dict:
    """Итоги вкладки «Долги»: суммы людей по направлению и валюте."""
    sums = {"they_owe": {}, "i_owe": {}}
    for person in people:
        for direction, by_currency in sums.items():
            for currency, amount in person[direction].items():
                by_currency[currency] = by_currency.get(currency, 0) + amount
    return totals(**sums)


def tab_person(people: list[dict], name: str) -> dict | None:
    """Строка человека на вкладке; None — человека нет в списке."""
    found = [person for person in people if person["person_name"] == name]
    return totals(found[0]["they_owe"], found[0]["i_owe"]) if found else None


async def main_screen(api) -> dict:
    """Главная: GET /api/dashboard/."""
    response = await api.get("/api/dashboard/")
    assert response.status_code == 200, response.text
    return response.json()


def main_totals(board: dict) -> dict:
    """Итоги блока долгов на главной. Одно число без валюты главная показывает рядом с суммами месяца —
    считаем его итогом в UZS; итоги по валютам ({валюта: сумма}) берём как есть."""
    def by_currency(value):
        return value if isinstance(value, dict) else {"UZS": value}
    return totals(by_currency(board["debts"]["they_owe_me"]), by_currency(board["debts"]["i_owe"]))


# --- Бот: обработчики напрямую, без Dispatcher; сообщение и нажатие — по шагу ------------------------------

def bot_message(text: str, user_id: int) -> MagicMock:
    """Сообщение пользователя боту; ответы бота копятся в message.answer."""
    message = MagicMock()
    message.text = text
    message.from_user.id = user_id
    message.chat.do = AsyncMock()
    message.answer = AsyncMock()
    return message


def press(message: MagicMock, label: str, user_id: int) -> MagicMock:
    """Нажатие кнопки label из ответов бота на message; такой кнопки нет — тупик сценария."""
    buttons = [button for call in message.answer.call_args_list
               for row in getattr(call.kwargs.get("reply_markup"), "inline_keyboard", [])
               for button in row]
    data = next((button.callback_data for button in buttons if button.text == label), None)
    if data is None:
        pytest.fail(f"тупик: в ответах бота нет кнопки «{label}»")
    callback = MagicMock()
    callback.data = data
    callback.from_user.id = user_id
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()
    return callback


async def bot_says(monkeypatch, parsed: dict, user_id: int = SCENARIO_USER, voice: bool = False) -> None:
    """Пользователь пишет боту текстом или голосом, ИИ-разбор (подменён) даёт parsed, пользователь жмёт
    «✅ Записать» — 2 шага."""
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))
    if voice:
        monkeypatch.setattr(settings, "yandex_stt_api_key", "test-key")
        monkeypatch.setattr(bot_voice, "_stt", AsyncMock(return_value="голосовое сообщение"))
        monkeypatch.setattr(bot_voice, "parse_text", AsyncMock(return_value=parsed))
        message = voice_message()
        message.from_user.id = user_id
        await bot_voice.handle_voice_message(message, state)
    else:
        monkeypatch.setattr(bot_transactions, "parse_text", AsyncMock(return_value=parsed))
        message = bot_message("текст пользователя", user_id)
        await bot_transactions.handle_text_message(message, state)
    await bot_transactions.handle_confirm(press(message, "✅ Записать", user_id), state)


def debt(kind: str, person: str, amount, currency: str = "UZS", due_date: str | None = None) -> dict:
    """Ответ ИИ-разбора на долг в формате core/ai/parser.py: debt_gave — я дал, debt_received — я взял."""
    return {"type": kind, "amount": amount, "currency": currency, "person_name": person,
            "due_date": due_date, "description": None}


async def bot_totals(user_id: int = SCENARIO_USER) -> dict:
    """Итоги, которые бот показывает по /debts; подпись «сум» — UZS. Разбор держится за нынешний текст
    /debts: шаг, который меняет этот текст, меняет и разбор."""
    message = bot_message("/debts", user_id)
    await bot_debts.cmd_debts(message)
    sums = {"they_owe": {}, "i_owe": {}}
    pattern = r"(Мне должны|Я должен): <b>([\d,.]+) ([^<]+)</b>"
    for label, amount, currency in re.findall(pattern, message.answer.call_args.args[0]):
        direction = "they_owe" if label == "Мне должны" else "i_owe"
        currency = "UZS" if currency == "сум" else currency
        sums[direction][currency] = sums[direction].get(currency, 0) + Decimal(amount.replace(",", ""))
    return totals(**sums)


# --- С1–С5 ---------------------------------------------------------------------------------------------------

async def test_c1_give_200000_to_new_person(api):
    """С1: Mini App выдаёт 200 000 сум новому человеку — один итог на вкладке и на главной, доход и расход
    месяца не меняются."""
    await add_operation(api, "income", 5_000_000, "Зарплата")
    await add_operation(api, "expense", 100_000, "Еда и рестораны")
    month_before = (await main_screen(api))["summary"]

    await add_tx(api, "give", "Азиз", 200_000)

    board = await main_screen(api)
    expected = totals({"UZS": 200_000}, {})
    assert {"вкладка": tab_totals(await tab_people(api)), "главная": main_totals(board),
            "месяц на главной": board["summary"]} == \
        {"вкладка": expected, "главная": expected, "месяц на главной": month_before}


@pytest.mark.xfail(strict=True, reason="С2: главная показывает долги только в UZS (they_owe_me, i_owe), доллары — "
                                       "только в debts.by_currency; ждёт главной по валютам на экране")
async def test_c2_take_50_usd(api, bot_db, monkeypatch):
    """С2: взять в долг 50 $ — итог в долларах отдельно, итог в сумах прежний; 12.50 USD — без округления.
    У Mini App и бота здесь разные пользователи: проверяем валюты, а видимость между каналами — С4 и С5."""
    await add_tx(api, "take", "Бобур", 100_000)
    await add_tx(api, "take", "Азиз", 50, "USD")
    await add_tx(api, "take", "Камола", 12.50, "USD")
    await bot_says(monkeypatch, debt("debt_received", "Бобур", 100_000), OTHER_USER)
    await bot_says(monkeypatch, debt("debt_received", "Азиз", 50, "USD"), OTHER_USER)

    people = await tab_people(api)
    mini_app = totals({}, {"UZS": 100_000, "USD": 62.5})
    assert {"вкладка": tab_totals(people), "вкладка, Камола": tab_person(people, "Камола"),
            "главная": main_totals(await main_screen(api)), "бот, /debts": await bot_totals(OTHER_USER)} == \
        {"вкладка": mini_app, "вкладка, Камола": totals({}, {"USD": 12.5}),
         "главная": mini_app, "бот, /debts": totals({}, {"UZS": 100_000, "USD": 50})}


@pytest.mark.xfail(strict=True, reason="С3: ИИ-разбор пишет «Азиз вернул 50 000» доходом, долг не уменьшается; "
                                       "тип «возврат долга» — в бэклоге, не в 0.12.0")
async def test_c3_partial_return_by_text(api, bot_db, monkeypatch):
    """С3: Азиз должен 200 000 сум и вернул 50 000 — сообщение и «✅ Записать»; остаток 150 000 в боте,
    на вкладке и на главной, доход месяца прежний."""
    await bot_says(monkeypatch, debt("debt_gave", "Азиз", 200_000))
    income_before = (await main_screen(api))["summary"]["income"]

    # Так по правилам core/ai/parser.py разбирается «Азиз вернул 50 000»: возврат мне — доход, без источника
    await bot_says(monkeypatch, {"type": "income", "amount": 50_000, "currency": "UZS", "category": "Прочее",
                                 "description": "Азиз вернул долг", "date": now_tashkent().strftime("%Y-%m-%d")})

    board = await main_screen(api)
    expected = totals({"UZS": 150_000}, {})
    assert {"бот, /debts": await bot_totals(), "вкладка": tab_totals(await tab_people(api)),
            "главная": main_totals(board), "доход месяца": board["summary"]["income"]} == \
        {"бот, /debts": expected, "вкладка": expected, "главная": expected, "доход месяца": income_before}


async def test_c4_voice_debt_visible_in_mini_app(api, bot_db, monkeypatch):
    """С4: голосовое «Дал Жасуру 300 000 на неделю» и «✅ Записать» — тот же долг и итог на вкладке «Долги»
    (в Mini App ещё 2 шага: «📱 Открыть приложение» и вкладка)."""
    week = (now_tashkent() + timedelta(days=7)).strftime("%Y-%m-%d")
    await bot_says(monkeypatch, debt("debt_gave", "Жасур", 300_000, due_date=week), voice=True)

    people = await tab_people(api)
    expected = totals({"UZS": 300_000}, {})
    assert {"вкладка, Жасур": tab_person(people, "Жасур"), "вкладка": tab_totals(people),
            "бот, /debts": await bot_totals()} == \
        {"вкладка, Жасур": expected, "вкладка": expected, "бот, /debts": expected}


@pytest.mark.xfail(strict=True, reason="С5: бот и вкладка сходятся, главная показывает долги только в UZS "
                                       "(they_owe_me, i_owe); ждёт главной по валютам на экране")
async def test_c5_same_totals_everywhere(api, bot_db, monkeypatch):
    """С5: долги в UZS и USD в обе стороны, часть возвращена, один закрыт; пишут Mini App и бот. Бот (/debts),
    вкладка и главная показывают одни итоги — сумму остатков открытых долгов, валюты не складываются."""
    await add_tx(api, "give", "Азиз", 200_000)
    await add_tx(api, "receive_return", "Азиз", 50_000)  # часть возвращена
    await add_tx(api, "give", "Сардор", 80_000)
    await add_tx(api, "receive_return", "Сардор", 80_000)  # закрыт
    await add_tx(api, "take", "Лола", 70_000)
    await add_tx(api, "take", "Бобур", 100, "USD")
    await bot_says(monkeypatch, debt("debt_gave", "Жасур", 300_000))
    await bot_says(monkeypatch, debt("debt_gave", "Дилшод", 25, "USD"))
    await bot_says(monkeypatch, debt("debt_received", "Камола", 40, "USD"))

    expected = totals({"UZS": 450_000, "USD": 25}, {"UZS": 70_000, "USD": 140})
    assert {"бот, /debts": await bot_totals(), "вкладка": tab_totals(await tab_people(api)),
            "главная": main_totals(await main_screen(api))} == \
        {"бот, /debts": expected, "вкладка": expected, "главная": expected}
