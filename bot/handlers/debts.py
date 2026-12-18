import re
from datetime import datetime
from decimal import Decimal
from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.keyboards.confirm import (
    person_action_keyboard, person_cancel_keyboard, person_currency_keyboard, person_list_keyboard,
)
from bot.keyboards.main_menu import MENU_TEXTS
from bot.states.debt import PersonDebt
from core.ai.parser import format_amount
from core.services.debts import (
    CURRENCIES, DebtServiceError, Person, debt_totals, issue_debt, list_people, person_history, repay_debts,
)
from db.base import async_session_maker
from db.models.debt import DebtDirection
from db.repositories.user_repo import UserRepository

router = Router()

# ── Тексты /debts и карточки человека по users.lang; узбекские — подряд, чтобы владелец прочитал и поправил ──
_T = {
    "ru": {
        "empty": "🤝 Долгов пока нет.",
        "title": "🤝 <b>Долги:</b>",
        "they_owe": "Мне должны",
        "i_owe": "Я должен",
        "choose": "Выбери человека:",
        "no_debt": "✅ Долгов нет",
        "history": "Последние операции:",
        "no_history": "Операций нет",
        "reopen": "Список устарел — открой /debts заново",
        "income": "📥 Приход",
        "expense": "📤 Расход",
        "back": "◀️ Назад",
    },
    "uz": {
        "empty": "🤝 Hozircha qarzlar yo'q.",
        "title": "🤝 <b>Qarzlar:</b>",
        "they_owe": "Menga qarzdor",
        "i_owe": "Men qarzdorman",
        "choose": "Odamni tanlang:",
        "no_debt": "✅ Qarz yo'q",
        "history": "Oxirgi amallar:",
        "no_history": "Amallar yo'q",
        "reopen": "Ro'yxat eskirgan — /debts ni qaytadan oching",
        "income": "📥 Kirim",
        "expense": "📤 Chiqim",
        "back": "◀️ Orqaga",
    },
}
_SIGNS = {"they_owe": "📥", "i_owe": "📤"}
_HISTORY_SIZE = 5  # сколько последних операций в карточке


async def save_debt_from_parsed(callback: CallbackQuery, parsed: dict):
    """Сохраняет долг из распознанных AI-данных."""
    direction = DebtDirection.THEY_OWE if parsed.get("type") == "debt_gave" else DebtDirection.I_OWE

    due_date = None
    due_str = parsed.get("due_date")
    if due_str:
        try:
            due_date = datetime.strptime(due_str, "%Y-%m-%d")
        except ValueError:
            pass

    try:
        async with async_session_maker() as session:
            debt = await issue_debt(
                session,
                user_id=callback.from_user.id,
                direction=direction.value,
                person_name=parsed.get("person_name", "?"),
                amount=Decimal(str(parsed["amount"])),
                currency=parsed.get("currency", "UZS"),
                due_date=due_date,
                description=parsed.get("description"),
            )
    except DebtServiceError as error:
        await callback.message.edit_text(
            f"❌ Долг не записан: {escape(str(error))}", parse_mode="HTML", reply_markup=None,
        )
        await callback.answer()
        return

    direction_text = "Мне должен" if direction == DebtDirection.THEY_OWE else "Я должен"
    await callback.message.edit_text(
        f"✅ Долг записан! (ID: #{debt.id})\n\n"
        f"👤 {direction_text}: <b>{escape(debt.person_name)}</b>\n"
        f"💰 <b>{format_amount(debt.amount, debt.currency)}</b>"
        + (f"\n📅 Срок: {due_date.strftime('%d.%m.%Y')}" if due_date else ""),
        parse_mode="HTML",
        reply_markup=None,
    )
    await callback.answer()


async def _lang(session, user_id: int) -> dict:
    """Тексты на языке пользователя; нет записи users или язык неизвестен — русский."""
    user = await UserRepository(session).get_by_telegram_id(user_id)
    return _T.get(user.lang if user else "ru", _T["ru"])


def _totals_lines(totals: dict, t: dict) -> list[str]:
    """Строка на каждую пару «направление, валюта» с остатком: валюты не складываются; порядок — CURRENCIES,
    старые коды — после них."""
    order = sorted(totals, key=lambda key: (key[1] not in CURRENCIES, CURRENCIES.index(key[1])
                                            if key[1] in CURRENCIES else 0, key[1]))
    return [f"{_SIGNS[direction]} {t[direction]}: <b>{format_amount(totals[d, currency], currency)}</b>"
            for direction in _SIGNS for d, currency in order if d == direction and totals[d, currency] > 0]


async def _show_persons_list(user_id: int, target: Message | CallbackQuery, state: FSMContext | None):
    """Список людей из list_people; имена по номерам кнопок — в данных состояния (без state — не сохраняются)."""
    async with async_session_maker() as session:
        t = await _lang(session, user_id)
        people = await list_people(session, user_id=user_id)
    if state is not None:
        await state.update_data(people=[person.name for person in people])

    reply = target.message.edit_text if isinstance(target, CallbackQuery) else target.answer
    if not people:
        await reply(t["empty"], reply_markup=None)
    else:
        totals: dict = {}
        for person in people:
            for key, left in person.totals.items():
                totals[key] = totals.get(key, 0) + left
        text = "\n".join([t["title"], "", *_totals_lines(totals, t), "", t["choose"]])
        await reply(text, parse_mode="HTML", reply_markup=person_list_keyboard(people))
    if isinstance(target, CallbackQuery):
        await target.answer()


def _card_text(person: Person, history: list, t: dict) -> str:
    """Карточка: остатки по валютам и последние операции из person_history."""
    lines = [f"👤 <b>{escape(person.name)}</b>", "", *(_totals_lines(person.totals, t) or [t["no_debt"]]),
             "", t["history"]]
    lines += [f"• {op.date:%d.%m.%Y} {escape(op.category or '')} {format_amount(op.amount, op.currency)}"
              for op in history[:_HISTORY_SIZE]] or [t["no_history"]]
    return "\n".join(lines)


@router.message(Command("debts"))
@router.message(F.text == "🤝 Долги")
async def cmd_debts(message: Message, state: FSMContext | None = None):
    await _show_persons_list(message.from_user.id, message, state)


@router.callback_query(F.data.startswith("person:"))
async def handle_person_callback(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    action = parts[1]
    user_id = callback.from_user.id

    # ── Назад к списку людей ──────────────────────────────
    if action == "list":
        await _show_persons_list(user_id, callback, state)
        return

    # Человек — из списка, сохранённого при показе: база могла измениться, номер кнопки — нет
    names = (await state.get_data()).get("people") or []
    idx = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else len(names)
    if idx >= len(names):
        async with async_session_maker() as session:
            t = await _lang(session, user_id)
        await callback.answer(t["reopen"], show_alert=True)
        return
    person_name = names[idx]

    # ── Просмотр человека ─────────────────────────────────
    if action == "view":
        async with async_session_maker() as session:
            t = await _lang(session, user_id)
            person = next((p for p in await list_people(session, user_id=user_id) if p.name == person_name),
                          Person(person_name, {}, {}, ()))
            history = await person_history(session, user_id=user_id, person_name=person_name)
        await callback.message.edit_text(
            _card_text(person, history, t), parse_mode="HTML",
            reply_markup=person_action_keyboard(idx, t["income"], t["expense"], t["back"]),
        )
        await callback.answer()
        return

    # ── Приход: человек вернул деньги ─────────────────────
    if action == "income":
        await state.set_state(PersonDebt.waiting_income_amount)
        await state.set_data({"person_name": person_name})  # без суммы и валюты прошлого, брошенного шага
        await callback.message.edit_text(
            f"📥 <b>Получил от {escape(person_name)}</b>\n\n"
            "Введи сумму:",
            parse_mode="HTML",
            reply_markup=person_cancel_keyboard(),
        )
        await callback.answer()
        return

    # ── Расход: я дал деньги ──────────────────────────────
    if action == "expense":
        await state.set_state(PersonDebt.waiting_expense_amount)
        await state.set_data({"person_name": person_name})
        await callback.message.edit_text(
            f"📤 <b>Дал {escape(person_name)}</b>\n\n"
            "Введи сумму:",
            parse_mode="HTML",
            reply_markup=person_cancel_keyboard(),
        )
        await callback.answer()
        return

    await callback.answer()


# «Приход» гасит «мне должны», «Расход» — «я должен»; без остатка в валюте — новый долг встречного направления
_REPAYS = {"income": "they_owe", "expense": "i_owe"}
_ISSUES = {"income": "i_owe", "expense": "they_owe"}
_TITLES = {"income": "Приход", "expense": "Расход"}
_AMOUNT = re.compile(r"\d{1,13}(\.\d{1,2})?")  # как у сервиса: до 13 цифр до точки и до двух после


def _parse_amount(text: str) -> str | None:
    """Сумма текстом: «12,5», «12.50», «50 000», «50,000» — строка для Decimal; иначе None (1e3, NaN, 0, −5, три
    знака). Запятая и ровно три цифры после — разделитель тысяч, иначе — дробная часть."""
    text = re.sub(r"\s", "", text)
    text = text.replace(",", "") if re.fullmatch(r"\d+,\d{3}", text) else text.replace(",", ".")
    return text if _AMOUNT.fullmatch(text) and Decimal(text) > 0 else None


def _open_currencies(totals: dict, direction: str) -> list[str]:
    """Валюты, где у человека есть остаток в этом направлении."""
    return sorted(currency for (d, currency), left in totals.items() if d == direction and left > 0)


async def _take_amount(message: Message, state: FSMContext, side: str) -> None:
    if message.text is None:  # голос, фото, стикер — ждём сумму дальше
        await message.answer("❌ Введи сумму текстом:")
        return
    amount = _parse_amount(message.text)
    if amount is None:
        await message.answer("❌ Введи сумму числом больше 0, до двух знаков после точки, например 12.50:")
        return
    person_name = (await state.get_data())["person_name"]
    await state.update_data(side=side, amount=amount)
    await state.set_state(PersonDebt.waiting_currency)
    await message.answer(f"💰 Сумма {amount} — выбери валюту:",
                         reply_markup=await _currency_markup(message.from_user.id, person_name, side))


async def _currency_markup(user_id: int, person_name: str, side: str):
    """Кнопки валют: сначала те, где у человека есть остаток к погашению, затем остальные."""
    async with async_session_maker() as session:
        totals = await debt_totals(session, user_id=user_id, person_name=person_name)
    first = _open_currencies(totals, _REPAYS[side])
    return person_currency_keyboard(first + [c for c in CURRENCIES if c not in first])


@router.message(PersonDebt.waiting_income_amount, ~F.text.in_(MENU_TEXTS))
async def handle_person_income(message: Message, state: FSMContext):
    """Человек вернул деньги: сумма текстом, затем кнопка валюты."""
    await _take_amount(message, state, "income")


@router.message(PersonDebt.waiting_expense_amount, ~F.text.in_(MENU_TEXTS))
async def handle_person_expense(message: Message, state: FSMContext):
    """Я дал деньги: сумма текстом, затем кнопка валюты."""
    await _take_amount(message, state, "expense")


@router.message(PersonDebt.waiting_currency, ~F.text.in_(MENU_TEXTS))
async def handle_currency_step_message(message: Message, state: FSMContext):
    """Текст, голос или фото на шаге валюты: не в разбор ИИ, а просьба нажать кнопку; шаг и сумма те же."""
    data = await state.get_data()
    await message.answer("Выбери валюту кнопкой или нажми «Отмена»:",
                         reply_markup=await _currency_markup(message.from_user.id, data["person_name"], data["side"]))


async def _write(user_id: int, person_name: str, side: str, amount: str, currency: str) -> str:
    """Пишет «Приход» или «Расход» сервисом долгов; возвращает ответ (HTML). Отказ сервиса — DebtServiceError."""
    repays = _REPAYS[side]
    name = escape(person_name)
    shown = format_amount(Decimal(amount), currency)
    async with async_session_maker() as session:
        totals = await debt_totals(session, user_id=user_id, person_name=person_name)
        if totals.get((repays, currency), 0) > 0:
            await repay_debts(session, user_id=user_id, direction=repays, person_name=person_name,
                              amount=amount, currency=currency, description=_TITLES[side])
            left = (await debt_totals(session, user_id=user_id, person_name=person_name)).get((repays, currency))
            head = f"{name} вернул" if side == "income" else f"Отдал {name}"
            status = f"Остаток: <b>{format_amount(left, currency)}</b>" if left else "Долг закрыт ✅"
            return f"✅ Записано! {head} <b>{shown}</b>\n📌 {status}"
        issues = _ISSUES[side]
        await issue_debt(session, user_id=user_id, direction=issues, person_name=person_name,
                         amount=amount, currency=currency, description=_TITLES[side])
        owed = (await debt_totals(session, user_id=user_id, person_name=person_name))[(issues, currency)]
    if side == "income":
        text = f"✅ Записано! Получил от {name} <b>{shown}</b>\n📤 Я должен {name}: <b>{format_amount(owed, currency)}</b>"
    else:
        text = f"✅ Записано! Дал {name} <b>{shown}</b>\n📥 {name} должен мне: <b>{format_amount(owed, currency)}</b>"
    untouched = _open_currencies(totals, repays)
    if untouched:
        whose = f"{name} должен мне" if side == "income" else f"Я должен {name}"
        text += f"\nℹ️ {whose} в {escape(', '.join(untouched))} — этот долг не тронут: валюты не складываются"
    return text


@router.callback_query(F.data.startswith("pdebt:"))
async def handle_person_debt_callback(callback: CallbackQuery, state: FSMContext):
    """Кнопки «Приход» и «Расход»: «Отмена» на шаге суммы или валюты и кнопка валюты."""
    if callback.data == "pdebt:cancel":
        await state.clear()
        await callback.message.edit_text("Отменено, ничего не записано.", reply_markup=None)
        await callback.answer()
        return

    data = await state.get_data()
    step = await state.get_state()
    if step == PersonDebt.writing.state:  # второе быстрое нажатие, пока первое пишет
        await callback.answer("⏳ Уже записываю…")
        return
    waiting = step == PersonDebt.waiting_currency.state
    if not waiting or not {"side", "amount", "person_name"} <= data.keys():
        await callback.message.edit_text("⏳ Шаг устарел — начни заново: /debts", reply_markup=None)
        await callback.answer()
        return

    currency = callback.data.split(":", 2)[2]
    # до первого обращения к базе: обновления разбираются параллельно, а здесь ещё нет точки переключения
    await state.set_state(PersonDebt.writing)
    try:
        text = await _write(callback.from_user.id, data["person_name"], data["side"], data["amount"], currency)
    except DebtServiceError as error:  # база та же, шаг валюты снова: можно выбрать другую валюту или «Отмена»
        await state.set_state(PersonDebt.waiting_currency)
        await callback.message.answer(
            f"❌ {escape(str(error))}\nВыбери другую валюту или нажми «Отмена».",
            reply_markup=callback.message.reply_markup,
        )
        await callback.answer()
        return
    await state.clear()
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=None)
    await callback.answer()
