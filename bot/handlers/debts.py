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
from bot.states.debt import PersonDebt
from core.ai.parser import format_amount
from core.services.debts import CURRENCIES, DebtServiceError, debt_totals, issue_debt, repay_debts
from db.base import async_session_maker
from db.models.debt import DebtDirection
from db.repositories.debt_repo import DebtRepository

router = Router()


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


async def _show_persons_list(user_id: int, target: Message | CallbackQuery):
    """Показывает список людей (общий метод для message и callback)."""
    async with async_session_maker() as session:
        repo = DebtRepository(session)
        persons = await repo.get_persons_summary(user_id)

    if not persons:
        text = "🤝 Долгов пока нет."
        if isinstance(target, CallbackQuery):
            await target.message.edit_text(text, reply_markup=None)
            await target.answer()
        else:
            await target.answer(text)
        return

    they_owe_total = sum(
        sum(p["they_owe"].values()) for p in persons
    )
    i_owe_total = sum(
        sum(p["i_owe"].values()) for p in persons
    )

    lines = ["🤝 <b>Долги:</b>\n"]
    if they_owe_total > 0:
        lines.append(f"📥 Мне должны: <b>{they_owe_total:,.0f} сум</b>")
    if i_owe_total > 0:
        lines.append(f"📤 Я должен: <b>{i_owe_total:,.0f} сум</b>")
    lines.append("\nВыбери человека:")

    kb = person_list_keyboard(persons)
    if isinstance(target, CallbackQuery):
        await target.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=kb)
        await target.answer()
    else:
        await target.answer("\n".join(lines), parse_mode="HTML", reply_markup=kb)


@router.message(Command("debts"))
@router.message(F.text == "🤝 Долги")
async def cmd_debts(message: Message):
    await _show_persons_list(message.from_user.id, message)


@router.callback_query(F.data.startswith("person:"))
async def handle_person_callback(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    action = parts[1]
    user_id = callback.from_user.id

    # ── Назад к списку людей ──────────────────────────────
    if action == "list":
        await _show_persons_list(user_id, callback)
        return

    idx = int(parts[2]) if len(parts) > 2 else 0

    # Получаем актуальный список людей и находим нужного по индексу
    async with async_session_maker() as session:
        repo = DebtRepository(session)
        persons = await repo.get_persons_summary(user_id)

    if idx >= len(persons):
        await callback.answer("Человек не найден", show_alert=True)
        return

    person = persons[idx]
    person_name = person["person_name"]

    # ── Просмотр человека ─────────────────────────────────
    if action == "view":
        they_owe = sum(person["they_owe"].values())
        i_owe = sum(person["i_owe"].values())
        net = they_owe - i_owe
        currency = (
            next(iter(person["they_owe"])) or
            next(iter(person["i_owe"]), "UZS")
        )

        if net > 0:
            balance_line = f"📥 Мне должны: <b>{net:,.0f} {escape(currency)}</b>"
        elif net < 0:
            balance_line = f"📤 Я должен: <b>{abs(net):,.0f} {escape(currency)}</b>"
        else:
            balance_line = "✅ Баланс нулевой"

        active = person["active_count"]
        text = (
            f"👤 <b>{escape(person_name)}</b>\n\n"
            f"{balance_line}\n"
            f"📊 Активных долгов: {active}"
        )
        await callback.message.edit_text(
            text, parse_mode="HTML",
            reply_markup=person_action_keyboard(idx),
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
    """Сумма текстом: «12,5», «12.50», «50 000» — строка для Decimal; иначе None (1e3, NaN, 0, −5, три знака)."""
    text = re.sub(r"\s", "", text).replace(",", ".")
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


@router.message(PersonDebt.waiting_income_amount)
async def handle_person_income(message: Message, state: FSMContext):
    """Человек вернул деньги: сумма текстом, затем кнопка валюты."""
    await _take_amount(message, state, "income")


@router.message(PersonDebt.waiting_expense_amount)
async def handle_person_expense(message: Message, state: FSMContext):
    """Я дал деньги: сумма текстом, затем кнопка валюты."""
    await _take_amount(message, state, "expense")


@router.message(PersonDebt.waiting_currency)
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
