from datetime import datetime
from html import escape

from core.utils.tz import now_tashkent

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.keyboards.confirm import person_action_keyboard, person_list_keyboard
from bot.states.debt import PersonDebt
from db.base import async_session_maker
from db.models.debt import DebtDirection
from db.repositories.debt_repo import DebtRepository
from db.repositories.transaction_repo import TransactionRepository

router = Router()


async def save_debt_from_parsed(callback: CallbackQuery, parsed: dict):
    """Сохраняет долг из распознанных AI-данных."""
    user_id = callback.from_user.id
    op_type = parsed.get("type")

    direction = DebtDirection.THEY_OWE if op_type == "debt_gave" else DebtDirection.I_OWE

    due_date = None
    due_str = parsed.get("due_date")
    if due_str:
        try:
            due_date = datetime.strptime(due_str, "%Y-%m-%d")
        except ValueError:
            pass

    async with async_session_maker() as session:
        repo = DebtRepository(session)
        debt = await repo.create(
            user_id=user_id,
            direction=direction,
            person_name=parsed.get("person_name", "?"),
            amount=parsed.get("amount", 0),
            currency=parsed.get("currency", "UZS"),
            due_date=due_date,
            description=parsed.get("description"),
        )
        person_name_val = parsed.get("person_name", "?")
        amount_val = parsed.get("amount", 0)
        currency_val = parsed.get("currency", "UZS")
        tx_repo = TransactionRepository(session)
        if direction == DebtDirection.THEY_OWE:
            await tx_repo.create(
                user_id=user_id, type="expense", amount=amount_val, currency=currency_val,
                category="Долг выдан", description=f"Дал в долг: {person_name_val}",
                source="debt_given", date=now_tashkent(),
            )
        else:
            await tx_repo.create(
                user_id=user_id, type="income", amount=amount_val, currency=currency_val,
                category="Долг получен", description=f"Взял в долг: {person_name_val}",
                source="debt_taken", date=now_tashkent(),
            )

    direction_text = "Мне должен" if direction == DebtDirection.THEY_OWE else "Я должен"
    await callback.message.edit_text(
        f"✅ Долг записан! (ID: #{debt.id})\n\n"
        f"👤 {direction_text}: <b>{escape(debt.person_name)}</b>\n"
        f"💰 <b>{debt.amount:,.0f} {escape(debt.currency)}</b>"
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
        await state.update_data(person_idx=idx, person_name=person_name)
        await callback.message.edit_text(
            f"📥 <b>Получил от {escape(person_name)}</b>\n\n"
            "Введи сумму:",
            parse_mode="HTML",
            reply_markup=None,
        )
        await callback.answer()
        return

    # ── Расход: я дал деньги ──────────────────────────────
    if action == "expense":
        await state.set_state(PersonDebt.waiting_expense_amount)
        await state.update_data(person_idx=idx, person_name=person_name)
        await callback.message.edit_text(
            f"📤 <b>Дал {escape(person_name)}</b>\n\n"
            "Введи сумму:",
            parse_mode="HTML",
            reply_markup=None,
        )
        await callback.answer()
        return

    await callback.answer()


@router.message(PersonDebt.waiting_income_amount)
async def handle_person_income(message: Message, state: FSMContext):
    """Человек вернул деньги → погашаем или уменьшаем долг."""
    text = message.text.strip().replace(" ", "").replace(",", ".")
    try:
        amount = float(text)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректную сумму числом:")
        return

    data = await state.get_data()
    person_name = data["person_name"]
    user_id = message.from_user.id
    await state.clear()

    async with async_session_maker() as session:
        repo = DebtRepository(session)
        # Ищем первый активный долг "они мне должны"
        all_debts = await repo.get_by_person(user_id, person_name)
        they_owe_debts = [
            d for d in all_debts
            if d.direction == "they_owe" and d.status != "closed"
        ]

        tx_repo = TransactionRepository(session)
        if they_owe_debts:
            debt = they_owe_debts[0]
            remaining = float(debt.amount) - float(debt.paid_amount)
            updated = await repo.mark_returned(debt.id, user_id, amount if amount < remaining else None)
            await tx_repo.create(
                user_id=user_id, type="income", amount=amount, currency=debt.currency,
                category="Долг возвращён", description=f"Вернул долг: {person_name}",
                source="debt_returned", date=now_tashkent(),
            )
            status = "закрыт ✅" if updated.status == "closed" else f"остаток {float(updated.amount) - float(updated.paid_amount):,.0f}"
            await message.answer(
                f"✅ Записано! {escape(person_name)} вернул <b>{amount:,.0f}</b> сум\n"
                f"📌 Долг {status}",
                parse_mode="HTML",
            )
        else:
            # Нет их долга — создаём новый (уменьшаем мой долг перед ними)
            await repo.create(
                user_id=user_id,
                direction=DebtDirection.I_OWE,
                person_name=person_name,
                amount=amount,
                currency="UZS",
                description="Приход",
            )
            await tx_repo.create(
                user_id=user_id, type="income", amount=amount, currency="UZS",
                category="Долг возвращён", description=f"Вернул долг: {person_name}",
                source="debt_returned", date=now_tashkent(),
            )
            await message.answer(
                f"✅ Записано! Получил от {escape(person_name)}: <b>{amount:,.0f} сум</b>",
                parse_mode="HTML",
            )


@router.message(PersonDebt.waiting_expense_amount)
async def handle_person_expense(message: Message, state: FSMContext):
    """Я дал деньги → создаём новый долг или увеличиваем существующий."""
    text = message.text.strip().replace(" ", "").replace(",", ".")
    try:
        amount = float(text)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректную сумму числом:")
        return

    data = await state.get_data()
    person_name = data["person_name"]
    user_id = message.from_user.id
    await state.clear()

    async with async_session_maker() as session:
        repo = DebtRepository(session)
        tx_repo = TransactionRepository(session)
        await repo.create(
            user_id=user_id,
            direction=DebtDirection.THEY_OWE,
            person_name=person_name,
            amount=amount,
            currency="UZS",
            description="Расход",
        )
        await tx_repo.create(
            user_id=user_id, type="expense", amount=amount, currency="UZS",
            category="Долг выдан", description=f"Дал в долг: {person_name}",
            source="debt_given", date=now_tashkent(),
        )

    await message.answer(
        f"✅ Записано! Дал {escape(person_name)}: <b>{amount:,.0f} сум</b>\n"
        f"📤 Долг {escape(person_name)} увеличен",
        parse_mode="HTML",
    )
