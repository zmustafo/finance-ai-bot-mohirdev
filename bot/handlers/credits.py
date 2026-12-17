from datetime import datetime
from html import escape

from core.utils.tz import now_tashkent

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton

from bot.keyboards.confirm import credit_action_keyboard, credit_list_keyboard
from bot.states.credit import AddCredit, PayCredit
from db.base import async_session_maker
from db.repositories.credit_repo import CreditRepository

router = Router()


def calc_monthly_payment(amount: float, rate: float, months: int) -> float:
    """Аннуитетный платёж."""
    if rate == 0:
        return amount / months
    r = rate / 100 / 12
    return amount * r * (1 + r) ** months / ((1 + r) ** months - 1)


@router.message(Command("credits"))
@router.message(F.text == "🏦 Кредиты")
async def cmd_credits(message: Message):
    user_id = message.from_user.id
    async with async_session_maker() as session:
        repo = CreditRepository(session)
        credits = await repo.get_all(user_id)

    if not credits:
        await message.answer(
            "🏦 Активных кредитов нет.\n\n"
            "Добавить кредит: /add_credit"
        )
        return

    total_debt = sum(c.remaining_amount for c in credits)
    lines = [f"🏦 <b>Кредиты:</b> (всего долг: {total_debt:,.0f})\n"]
    for c in credits:
        next_pay = c.next_payment_date.strftime("%d.%m") if c.next_payment_date else "—"
        lines.append(
            f"• {escape(c.bank_name)}: остаток <b>{c.remaining_amount:,.0f} {escape(c.currency)}</b>\n"
            f"  💳 {c.monthly_payment:,.0f}/мес | следующий платёж: {next_pay}"
        )

    await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=credit_list_keyboard(credits),
    )


@router.message(Command("add_credit"))
async def cmd_add_credit(message: Message, state: FSMContext):
    await state.set_state(AddCredit.enter_bank)
    await message.answer("🏦 Введи название банка:")


@router.message(AddCredit.enter_bank)
async def add_credit_bank(message: Message, state: FSMContext):
    await state.update_data(bank_name=message.text.strip())
    await state.set_state(AddCredit.enter_amount)
    await message.answer("💰 Введи сумму кредита:")


@router.message(AddCredit.enter_amount)
async def add_credit_amount(message: Message, state: FSMContext):
    text = message.text.strip().replace(" ", "").replace(",", ".")
    try:
        amount = float(text)
    except ValueError:
        await message.answer("❌ Неверная сумма. Введи число:")
        return
    await state.update_data(amount=amount)
    await state.set_state(AddCredit.enter_rate)
    await message.answer("📈 Введи процентную ставку годовых (например: 24).\nЕсли беспроцентный — введи 0:")


@router.message(AddCredit.enter_rate)
async def add_credit_rate(message: Message, state: FSMContext):
    try:
        rate = float(message.text.strip().replace(",", "."))
    except ValueError:
        await message.answer("❌ Неверная ставка. Введи число:")
        return
    await state.update_data(rate=rate)
    await state.set_state(AddCredit.enter_duration)
    await message.answer("📅 На сколько месяцев кредит?")


@router.message(AddCredit.enter_duration)
async def add_credit_duration(message: Message, state: FSMContext):
    try:
        months = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Введи целое число месяцев:")
        return
    await state.update_data(months=months)
    await state.set_state(AddCredit.enter_start_date)
    await message.answer("📅 Дата начала (например: 01.01.2025). Или напиши <code>сегодня</code>:", parse_mode="HTML")


@router.message(AddCredit.enter_start_date)
async def add_credit_start_date(message: Message, state: FSMContext):
    text = message.text.strip().lower()
    if text in ("сегодня", "today"):
        start_date = now_tashkent()
    else:
        try:
            start_date = datetime.strptime(text, "%d.%m.%Y")
        except ValueError:
            await message.answer("❌ Неверный формат. Введи дату как 01.01.2025 или напиши «сегодня»:")
            return

    data = await state.get_data()
    amount = data["amount"]
    rate = data["rate"]
    months = data["months"]
    monthly = calc_monthly_payment(amount, rate, months)

    # Следующий платёж — через месяц от старта
    next_month = start_date.month % 12 + 1
    next_year = start_date.year + (1 if start_date.month == 12 else 0)
    next_payment = start_date.replace(year=next_year, month=next_month)

    await state.update_data(start_date=start_date, next_payment=next_payment, monthly=monthly)
    await state.set_state(AddCredit.confirm)

    await message.answer(
        f"✅ <b>Кредит:</b>\n\n"
        f"🏦 Банк: <b>{escape(data['bank_name'])}</b>\n"
        f"💰 Сумма: <b>{amount:,.0f} UZS</b>\n"
        f"📈 Ставка: <b>{rate}% годовых</b>\n"
        f"📅 Срок: <b>{months} мес.</b>\n"
        f"💳 Ежемесячный платёж: <b>{monthly:,.0f} UZS</b>\n"
        f"📅 Первый платёж: <b>{next_payment.strftime('%d.%m.%Y')}</b>\n\n"
        "Сохранить? (да / нет)",
        parse_mode="HTML",
    )


@router.message(AddCredit.confirm)
async def add_credit_confirm(message: Message, state: FSMContext):
    if message.text.strip().lower() not in ("да", "yes", "ок", "ok", "+"):
        await state.clear()
        await message.answer("❌ Отменено.")
        return

    data = await state.get_data()
    user_id = message.from_user.id
    await state.clear()

    async with async_session_maker() as session:
        repo = CreditRepository(session)
        credit = await repo.create(
            user_id=user_id,
            bank_name=data["bank_name"],
            total_amount=data["amount"],
            currency="UZS",
            interest_rate=data["rate"],
            duration_months=data["months"],
            monthly_payment=data["monthly"],
            start_date=data["start_date"],
            next_payment_date=data["next_payment"],
        )

    await message.answer(f"✅ Кредит в {escape(credit.bank_name)} добавлен! (ID: #{credit.id})")


@router.callback_query(F.data.startswith("credit:"))
async def handle_credit_callback(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    action = parts[1]
    credit_id = int(parts[2]) if len(parts) > 2 else None
    user_id = callback.from_user.id

    async with async_session_maker() as session:
        repo = CreditRepository(session)

        if action == "view":
            credit = await repo.get_by_id(credit_id, user_id)
            if not credit:
                await callback.answer("Кредит не найден", show_alert=True)
                return
            progress = int(credit.paid_amount / credit.total_amount * 100) if credit.total_amount else 0
            next_pay = credit.next_payment_date.strftime("%d.%m.%Y") if credit.next_payment_date else "—"
            text = (
                f"🏦 <b>{escape(credit.bank_name)}</b>\n\n"
                f"💰 Общая сумма: {credit.total_amount:,.0f} {escape(credit.currency)}\n"
                f"✅ Выплачено: {credit.paid_amount:,.0f} ({progress}%)\n"
                f"📌 Остаток: <b>{credit.remaining_amount:,.0f}</b>\n"
                f"💳 Платёж/мес: {credit.monthly_payment:,.0f}\n"
                f"📅 Следующий платёж: <b>{next_pay}</b>"
            )
            await callback.message.edit_text(
                text, parse_mode="HTML", reply_markup=credit_action_keyboard(credit_id)
            )

        elif action == "pay":
            credit = await repo.get_by_id(credit_id, user_id)
            if not credit:
                await callback.answer("Кредит не найден", show_alert=True)
                return
            # Спрашиваем сумму
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(
                    text=f"💳 Стандартный платёж {credit.monthly_payment:,.0f} сум",
                    callback_data=f"credit:pay_std:{credit_id}",
                )
            ]])
            await callback.message.edit_text(
                f"💳 <b>Внести платёж по кредиту {escape(credit.bank_name)}</b>\n\n"
                f"Введи произвольную сумму или нажми кнопку:",
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            await state.set_state(PayCredit.enter_amount)
            await state.update_data(credit_id=credit_id)
            await callback.answer()
            return

        elif action == "pay_std":
            credit = await repo.get_by_id(credit_id, user_id)
            if credit:
                updated = await repo.add_payment(credit_id, user_id, float(credit.monthly_payment))
                await callback.answer(f"✅ Внесено {credit.monthly_payment:,.0f} сум!")
                status = "закрыт 🎉" if not updated.is_active else f"остаток {updated.remaining_amount:,.0f} сум"
                await callback.message.edit_text(
                    f"✅ Платёж <b>{credit.monthly_payment:,.0f} сум</b> внесён!\n"
                    f"🏦 {escape(credit.bank_name)}: {status}",
                    parse_mode="HTML",
                )
            return

        elif action == "schedule":
            credit = await repo.get_by_id(credit_id, user_id)
            if not credit:
                await callback.answer("Кредит не найден", show_alert=True)
                return
            lines = [f"📋 <b>График платежей — {escape(credit.bank_name)}</b>\n"]
            remaining = float(credit.total_amount) - float(credit.paid_amount)
            paid_months = credit.paid_months
            r = float(credit.interest_rate or 0) / 100 / 12
            next_date = credit.next_payment_date
            for i in range(1, min(credit.duration_months - paid_months + 1, 13)):
                month_num = paid_months + i
                if r > 0:
                    interest = remaining * r
                    principal = float(credit.monthly_payment) - interest
                else:
                    principal = float(credit.monthly_payment)
                    interest = 0
                remaining = max(0, remaining - principal)
                date_str = next_date.strftime("%d.%m.%Y") if next_date else "—"
                status = "✅" if month_num <= paid_months else ("📌" if i == 1 else "  ")
                lines.append(
                    f"{status} {month_num}/{credit.duration_months} | {date_str} | "
                    f"<b>{credit.monthly_payment:,.0f}</b> сум"
                )
                if next_date:
                    nm = next_date.month % 12 + 1
                    ny = next_date.year + (1 if next_date.month == 12 else 0)
                    next_date = next_date.replace(year=ny, month=nm)
                if remaining <= 0:
                    break
            if credit.duration_months - paid_months > 12:
                lines.append(f"\n<i>...и ещё {credit.duration_months - paid_months - 12} платежей</i>")
            back_kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="◀️ Назад", callback_data=f"credit:view:{credit_id}")
            ]])
            await callback.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb)
            await callback.answer()
            return

        elif action == "list":
            credits = await repo.get_all(user_id)
            if not credits:
                await callback.message.edit_text(
                    "🏦 Активных кредитов нет.\n\nДобавить кредит: /add_credit",
                    reply_markup=None,
                )
                await callback.answer()
                return
            total_debt = sum(c.remaining_amount for c in credits)
            lines = [f"🏦 <b>Кредиты:</b> (всего долг: {total_debt:,.0f})\n"]
            for c in credits:
                next_pay = c.next_payment_date.strftime("%d.%m") if c.next_payment_date else "—"
                lines.append(
                    f"• {escape(c.bank_name)}: остаток <b>{c.remaining_amount:,.0f} {escape(c.currency)}</b>\n"
                    f"  💳 {c.monthly_payment:,.0f}/мес | следующий платёж: {next_pay}"
                )
            await callback.message.edit_text(
                "\n".join(lines),
                parse_mode="HTML",
                reply_markup=credit_list_keyboard(credits),
            )
            await callback.answer()
            return

    await callback.answer()


@router.message(PayCredit.enter_amount)
async def pay_credit_custom_amount(message: Message, state: FSMContext):
    text = message.text.strip().replace(" ", "").replace(",", ".")
    try:
        amount = float(text)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректную сумму числом:")
        return

    data = await state.get_data()
    credit_id = data.get("credit_id")
    await state.clear()

    async with async_session_maker() as session:
        repo = CreditRepository(session)
        credit = await repo.get_by_id(credit_id, message.from_user.id)
        if not credit:
            await message.answer("❌ Кредит не найден.")
            return
        updated = await repo.add_payment(credit_id, message.from_user.id, amount)

    status = "закрыт 🎉" if not updated.is_active else f"остаток {updated.remaining_amount:,.0f} сум"
    await message.answer(
        f"✅ Платёж <b>{amount:,.0f} сум</b> внесён!\n"
        f"🏦 {escape(credit.bank_name)}: {status}",
        parse_mode="HTML",
    )
