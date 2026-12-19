import re
import secrets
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

# ── Тексты раздела долгов по users.lang: /debts, карточка, «Приход» и «Расход»; узбекские — подряд, чтобы владелец
# прочитал и поправил. {name} — имя (уже экранировано), {shown}, {owed}, {left}, {before}, {after} — суммы, {codes} и
# {currency} — валюты, {reason} — причина отказа (строка ret_…); ret_… — карточка возврата из ИИ-разбора ──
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
        "cancel": "❌ Отмена",
        "step_income": "📥 <b>Получил от {name}</b>\n\nВведи сумму:",
        "step_expense": "📤 <b>Дал {name}</b>\n\nВведи сумму:",
        "amount_text": "❌ Введи сумму текстом:",
        "amount_bad": "❌ Введи сумму числом больше 0, до двух знаков после точки, например 12.50:",
        "pick_currency": "💰 Сумма {amount} — выбери валюту:",
        "currency_button": "Выбери валюту кнопкой или нажми «Отмена»:",
        "repaid_income": "✅ Записано! {name} вернул <b>{shown}</b>\n📌 {status}",
        "repaid_expense": "✅ Записано! Отдал {name} <b>{shown}</b>\n📌 {status}",
        "left": "Остаток: <b>{left}</b>",
        "closed": "Долг закрыт ✅",
        "issued_income": "✅ Записано! Получил от {name} <b>{shown}</b>\n📤 Я должен {name}: <b>{owed}</b>",
        "issued_expense": "✅ Записано! Дал {name} <b>{shown}</b>\n📥 {name} должен мне: <b>{owed}</b>",
        "untouched_income": "\nℹ️ {name} должен мне в {codes} — этот долг не тронут: валюты не складываются",
        "untouched_expense": "\nℹ️ Я должен {name} в {codes} — этот долг не тронут: валюты не складываются",
        "refused": "❌ {error}\nВыбери другую валюту или нажми «Отмена».",
        "cancelled": "Отменено, ничего не записано.",
        "busy": "⏳ Уже записываю…",
        "stale": "⏳ Шаг устарел — начни заново: /debts",
        "ret_title": "🤝 <b>Возврат долга</b>",
        "ret_they_owe": "📥 Мне вернули — {name}: <b>{shown}</b>",
        "ret_i_owe": "📤 Я вернул — {name}: <b>{shown}</b>",
        "ret_left": "📌 Остаток: {before} → {after}",
        "ret_cannot": "❌ Возврат нельзя записать: {reason}",
        "ret_failed": "❌ Возврат не записан: {reason}",
        "ret_none_they_owe": "{name} не должен мне в {currency}.",
        "ret_none_i_owe": "я не должен {name} в {currency}.",
        "ret_over": "сумма {shown} больше остатка {left}.",
        "ret_currency": "валюта не распознана. Валюты: {codes} — напиши ещё раз с одной из них.",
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
        "cancel": "❌ Bekor qilish",
        "step_income": "📥 <b>Kirim: {name}</b>\n\nSummani kiriting:",
        "step_expense": "📤 <b>Chiqim: {name}</b>\n\nSummani kiriting:",
        "amount_text": "❌ Summani matn bilan kiriting:",
        "amount_bad": "❌ Summani 0 dan katta son bilan kiriting, nuqtadan keyin ko'pi bilan ikki raqam, masalan 12.50:",
        "pick_currency": "💰 Summa {amount} — valyutani tanlang:",
        "currency_button": "Valyutani tugma bilan tanlang yoki «Bekor qilish»ni bosing:",
        "repaid_income": "✅ Yozildi! {name} qaytardi: <b>{shown}</b>\n📌 {status}",
        "repaid_expense": "✅ Yozildi! Qaytardim — {name}: <b>{shown}</b>\n📌 {status}",
        "left": "Qoldiq: <b>{left}</b>",
        "closed": "Qarz yopildi ✅",
        "issued_income": "✅ Yozildi! Oldim — {name}: <b>{shown}</b>\n📤 Men qarzdorman — {name}: <b>{owed}</b>",
        "issued_expense": "✅ Yozildi! Berdim — {name}: <b>{shown}</b>\n📥 {name} menga qarzdor: <b>{owed}</b>",
        "untouched_income": "\nℹ️ {name} menga {codes} valyutasida qarzdor — bu qarzga tegilmadi: valyutalar qo'shilmaydi",
        "untouched_expense": "\nℹ️ Men {name} oldida {codes} valyutasida qarzdorman — bu qarzga tegilmadi: valyutalar qo'shilmaydi",
        "refused": "❌ {error}\nBoshqa valyutani tanlang yoki «Bekor qilish»ni bosing.",
        "cancelled": "Bekor qilindi, hech narsa yozilmadi.",
        "busy": "⏳ Yozyapman…",
        "stale": "⏳ Qadam eskirgan — qaytadan boshlang: /debts",
        "ret_title": "🤝 <b>Qarzni qaytarish</b>",
        "ret_they_owe": "📥 Menga qaytarildi — {name}: <b>{shown}</b>",
        "ret_i_owe": "📤 Qaytardim — {name}: <b>{shown}</b>",
        "ret_left": "📌 Qoldiq: {before} → {after}",
        "ret_cannot": "❌ Qaytarishni yozib bo'lmaydi: {reason}",
        "ret_failed": "❌ Qaytarish yozilmadi: {reason}",
        "ret_none_they_owe": "{name} menga {currency} da qarzdor emas.",
        "ret_none_i_owe": "men {name} oldida {currency} da qarzdor emasman.",
        "ret_over": "summa {shown} qoldiqdan ({left}) katta.",
        "ret_currency": "valyuta aniqlanmadi. Valyutalar: {codes} — ulardan biri bilan qaytadan yozing.",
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


async def open_debt_names(user_id: int) -> list[str]:
    """Имена людей пользователя с открытым долгом — остаток больше нуля хотя бы в одной паре «направление, валюта»;
    то же чтение, что у /debts. Для ИИ-разбора возврата долга: модель видит только имена, без сумм и сроков."""
    async with async_session_maker() as session:
        people = await list_people(session, user_id=user_id)
    return [person.name for person in people if any(left > 0 for left in person.totals.values())]


def _return_reason(parsed: dict, totals: dict, t: dict) -> str | None:
    """Почему возврат из разбора debt_return не записать по остаткам totals человека; None — можно."""
    if parsed.get("currency_refused") or parsed.get("currency") not in CURRENCIES:
        return t["ret_currency"].format(codes=", ".join(CURRENCIES))
    direction, currency = parsed["direction"], parsed["currency"]
    left = totals.get((direction, currency), 0)
    if left <= 0:
        return t[f"ret_none_{direction}"].format(name=escape(parsed["person_name"]), currency=currency)
    if Decimal(parsed["amount"]) > left:
        return t["ret_over"].format(shown=format_amount(parsed["amount"], currency),
                                    left=format_amount(left, currency))
    return None


async def _return_state(user_id: int, person_name: str) -> tuple[dict, dict]:
    """Тексты на языке пользователя и остатки человека — заново из базы, только чтение."""
    async with async_session_maker() as session:
        return await _lang(session, user_id), await debt_totals(session, user_id=user_id, person_name=person_name)


async def debt_return_card(user_id: int, parsed: dict) -> tuple[str, bool]:
    """Карточка возврата долга из разбора debt_return (HTML) и можно ли его записать; отказ — карточка с причиной.
    Остаток «было → станет» — из базы; база не меняется."""
    t, totals = await _return_state(user_id, parsed["person_name"])
    reason = _return_reason(parsed, totals, t)
    if reason:
        return t["ret_cannot"].format(reason=reason), False
    direction, currency, amount = parsed["direction"], parsed["currency"], Decimal(parsed["amount"])
    before = totals[direction, currency]
    return "\n".join([
        t["ret_title"], "",
        t[f"ret_{direction}"].format(name=escape(parsed["person_name"]), shown=format_amount(amount, currency)),
        t["ret_left"].format(before=format_amount(before, currency), after=format_amount(before - amount, currency)),
    ]), True


async def save_debt_return(callback: CallbackQuery, parsed: dict) -> None:
    """«✅ Записать» у карточки возврата: repay_debts по свежему остатку, данные карточки на веру не берутся. Отказ
    сервиса — «не записан» с причиной по остаткам из базы; успех — новый остаток, заново прочитанный из базы."""
    user_id, person_name = callback.from_user.id, parsed["person_name"]
    direction, currency = parsed["direction"], parsed.get("currency")
    try:
        async with async_session_maker() as session:
            await repay_debts(session, user_id=user_id, direction=direction, person_name=person_name,
                              amount=Decimal(parsed["amount"]), currency=currency)
    except DebtServiceError as error:
        t, totals = await _return_state(user_id, person_name)
        reason = _return_reason(parsed, totals, t) or escape(str(error))
        await callback.message.edit_text(t["ret_failed"].format(reason=reason), parse_mode="HTML", reply_markup=None)
        await callback.answer()
        return
    t, totals = await _return_state(user_id, person_name)
    left = totals.get((direction, currency))
    status = t["left"].format(left=format_amount(left, currency)) if left else t["closed"]
    side = "income" if direction == "they_owe" else "expense"
    await callback.message.edit_text(
        t[f"repaid_{side}"].format(name=escape(person_name), shown=format_amount(parsed["amount"], currency),
                                   status=status),
        parse_mode="HTML", reply_markup=None,
    )
    await callback.answer()


async def _lang(session, user_id: int) -> dict:
    """Тексты на языке пользователя; нет записи users или язык неизвестен — русский."""
    user = await UserRepository(session).get_by_telegram_id(user_id)
    return _T.get(user.lang if user else "ru", _T["ru"])


async def _texts(user_id: int) -> dict:
    async with async_session_maker() as session:
        return await _lang(session, user_id)


def _totals_lines(totals: dict, t: dict) -> list[str]:
    """Строка на каждую пару «направление, валюта» с остатком: валюты не складываются; порядок — CURRENCIES,
    старые коды — после них."""
    order = sorted(totals, key=lambda key: (key[1] not in CURRENCIES, CURRENCIES.index(key[1])
                                            if key[1] in CURRENCIES else 0, key[1]))
    return [f"{_SIGNS[direction]} {t[direction]}: <b>{format_amount(totals[d, currency], currency)}</b>"
            for direction in _SIGNS for d, currency in order if d == direction and totals[d, currency] > 0]


async def _show_persons_list(user_id: int, target: Message | CallbackQuery, state: FSMContext | None):
    """Список людей из list_people; имена по номерам кнопок и метка этого списка ver — в данных состояния (без state —
    не сохраняются). Метка на каждой кнопке: кнопка старого сообщения после нового /debts не откроет другого человека."""
    async with async_session_maker() as session:
        t = await _lang(session, user_id)
        people = await list_people(session, user_id=user_id)
    ver = secrets.token_hex(4)
    if state is not None:
        await state.update_data(people=[person.name for person in people], ver=ver)

    reply = target.message.edit_text if isinstance(target, CallbackQuery) else target.answer
    if not people:
        await reply(t["empty"], reply_markup=None)
    else:
        totals: dict = {}
        for person in people:
            for key, left in person.totals.items():
                totals[key] = totals.get(key, 0) + left
        text = "\n".join([t["title"], "", *_totals_lines(totals, t), "", t["choose"]])
        await reply(text, parse_mode="HTML", reply_markup=person_list_keyboard(people, ver))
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

    # Человек — из списка, сохранённого при показе: база могла измениться, номер кнопки — нет. Метка списка на кнопке
    # (person:<действие>:<номер>:<метка>) — та же, что в состоянии, иначе кнопка от другого, старого списка
    data = await state.get_data()
    names = data.get("people") or []
    idx = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else len(names)
    ver = parts[3] if len(parts) > 3 else ""
    t = await _texts(user_id)
    if idx >= len(names) or ver != data.get("ver", ""):
        await callback.answer(t["reopen"], show_alert=True)
        return
    person_name = names[idx]

    # ── Просмотр человека ─────────────────────────────────
    if action == "view":
        async with async_session_maker() as session:
            person = next((p for p in await list_people(session, user_id=user_id) if p.name == person_name),
                          Person(person_name, {}, {}, ()))
            history = await person_history(session, user_id=user_id, person_name=person_name)
        await callback.message.edit_text(
            _card_text(person, history, t), parse_mode="HTML",
            reply_markup=person_action_keyboard(idx, ver, t["income"], t["expense"], t["back"]),
        )
        await callback.answer()
        return

    # ── Приход (человек вернул деньги) и Расход (я дал деньги) ──
    if action in _REPAYS:
        await state.set_state(PersonDebt.waiting_income_amount if action == "income"
                              else PersonDebt.waiting_expense_amount)
        await state.set_data({"person_name": person_name})  # без суммы и валюты прошлого, брошенного шага
        await callback.message.edit_text(
            t[f"step_{action}"].format(name=escape(person_name)),
            parse_mode="HTML",
            reply_markup=person_cancel_keyboard(t["cancel"]),
        )
        await callback.answer()
        return

    await callback.answer()


# «Приход» гасит «мне должны», «Расход» — «я должен»; без остатка в валюте — новый долг встречного направления
_REPAYS = {"income": "they_owe", "expense": "i_owe"}
_ISSUES = {"income": "i_owe", "expense": "they_owe"}
_TITLES = {"income": "Приход", "expense": "Расход"}  # описание операции в базе, не текст ответа
_AMOUNT = re.compile(r"\d{1,13}(\.\d{1,2})?")  # как у сервиса: до 13 цифр до точки и до двух после


def _parse_amount(text: str) -> str | None:
    """Сумма текстом: «12,5», «12.50», «50 000», «50,000» — строка для Decimal; иначе None (1e3, NaN, 0, −5, три
    знака). Запятая — разделитель тысяч, только если перед ней 1–3 цифры без ведущего нуля и после ровно три:
    «0,500» и «1234,567» — дробь с тремя знаками, отказ, а не сумма в 1000 раз больше."""
    text = re.sub(r"\s", "", text)
    text = text.replace(",", "") if re.fullmatch(r"[1-9]\d{0,2},\d{3}", text) else text.replace(",", ".")
    return text if _AMOUNT.fullmatch(text) and Decimal(text) > 0 else None


def _open_currencies(totals: dict, direction: str) -> list[str]:
    """Валюты, где у человека есть остаток в этом направлении."""
    return sorted(currency for (d, currency), left in totals.items() if d == direction and left > 0)


async def _take_amount(message: Message, state: FSMContext, side: str) -> None:
    t = await _texts(message.from_user.id)
    if message.text is None:  # голос, фото, стикер — ждём сумму дальше
        await message.answer(t["amount_text"])
        return
    amount = _parse_amount(message.text)
    if amount is None:
        await message.answer(t["amount_bad"])
        return
    person_name = (await state.get_data())["person_name"]
    await state.update_data(side=side, amount=amount)
    await state.set_state(PersonDebt.waiting_currency)
    await message.answer(t["pick_currency"].format(amount=amount),
                         reply_markup=await _currency_markup(message.from_user.id, person_name, side, t))


async def _currency_markup(user_id: int, person_name: str, side: str, t: dict):
    """Кнопки валют: сначала те, где у человека есть остаток к погашению, затем остальные."""
    async with async_session_maker() as session:
        totals = await debt_totals(session, user_id=user_id, person_name=person_name)
    first = _open_currencies(totals, _REPAYS[side])
    return person_currency_keyboard(first + [c for c in CURRENCIES if c not in first], t["cancel"])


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
    t = await _texts(message.from_user.id)
    await message.answer(t["currency_button"],
                         reply_markup=await _currency_markup(message.from_user.id, data["person_name"], data["side"], t))


async def _write(user_id: int, person_name: str, side: str, amount: str, currency: str, t: dict) -> str:
    """Пишет «Приход» или «Расход» сервисом долгов; возвращает ответ (HTML) на языке t. Отказ сервиса —
    DebtServiceError."""
    repays = _REPAYS[side]
    name = escape(person_name)
    shown = format_amount(Decimal(amount), currency)
    async with async_session_maker() as session:
        totals = await debt_totals(session, user_id=user_id, person_name=person_name)
        if totals.get((repays, currency), 0) > 0:
            await repay_debts(session, user_id=user_id, direction=repays, person_name=person_name,
                              amount=amount, currency=currency, description=_TITLES[side])
            left = (await debt_totals(session, user_id=user_id, person_name=person_name)).get((repays, currency))
            status = t["left"].format(left=format_amount(left, currency)) if left else t["closed"]
            return t[f"repaid_{side}"].format(name=name, shown=shown, status=status)
        issues = _ISSUES[side]
        await issue_debt(session, user_id=user_id, direction=issues, person_name=person_name,
                         amount=amount, currency=currency, description=_TITLES[side])
        owed = (await debt_totals(session, user_id=user_id, person_name=person_name))[(issues, currency)]
    text = t[f"issued_{side}"].format(name=name, shown=shown, owed=format_amount(owed, currency))
    untouched = _open_currencies(totals, repays)
    if untouched:
        text += t[f"untouched_{side}"].format(name=name, codes=escape(", ".join(untouched)))
    return text


@router.callback_query(F.data.startswith("pdebt:"))
async def handle_person_debt_callback(callback: CallbackQuery, state: FSMContext):
    """Кнопки «Приход» и «Расход»: «Отмена» на шаге суммы или валюты и кнопка валюты."""
    if callback.data == "pdebt:cancel":
        await state.clear()
        await callback.message.edit_text((await _texts(callback.from_user.id))["cancelled"], reply_markup=None)
        await callback.answer()
        return

    data = await state.get_data()
    step = await state.get_state()
    if step == PersonDebt.writing.state:  # второе быстрое нажатие, пока первое пишет
        await callback.answer((await _texts(callback.from_user.id))["busy"])
        return
    waiting = step == PersonDebt.waiting_currency.state
    if not waiting or not {"side", "amount", "person_name"} <= data.keys():
        await callback.message.edit_text((await _texts(callback.from_user.id))["stale"], reply_markup=None)
        await callback.answer()
        return

    currency = callback.data.split(":", 2)[2]
    # до первого обращения к базе: обновления разбираются параллельно, а здесь ещё нет точки переключения
    await state.set_state(PersonDebt.writing)
    t = await _texts(callback.from_user.id)
    try:
        text = await _write(callback.from_user.id, data["person_name"], data["side"], data["amount"], currency, t)
    except DebtServiceError as error:  # база та же, шаг валюты снова: можно выбрать другую валюту или «Отмена»
        await state.set_state(PersonDebt.waiting_currency)
        await callback.message.answer(
            t["refused"].format(error=escape(str(error))),
            reply_markup=callback.message.reply_markup,
        )
        await callback.answer()
        return
    await state.clear()
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=None)
    await callback.answer()
