"""
Обработчик текстовых сообщений — главный поток:
текст → AI-парсинг → карточка подтверждения → сохранение в БД.
"""
from datetime import datetime, timedelta
from html import escape

from core.utils.tz import now_tashkent

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.handlers.debts import debt_return_card, open_debt_names, save_debt_from_parsed, save_debt_return
from bot.keyboards.confirm import confirm_keyboard
from bot.keyboards.main_menu import MENU_TEXTS
from bot.states.transaction import TransactionConfirm
from core.ai.parser import format_confirmation_text, parse_text
from db.base import async_session_maker
from db.repositories.transaction_repo import TransactionRepository

router = Router()


@router.message(F.text & ~F.text.startswith("/") & ~F.text.in_(MENU_TEXTS))  # команды — их обработчикам, /history ниже
async def handle_text_message(message: Message, state: FSMContext):
    """Ловит любой текст (не команду и не кнопку меню) и пытается распознать операцию."""
    await message.chat.do("typing")

    parsed = await parse_text(message.text, names=await open_debt_names(message.from_user.id))
    op_type = parsed.get("type", "unknown")

    if op_type == "unknown":
        await message.answer(
            f"🤔 Не смог распознать операцию.\n"
            f"<i>{escape(str(parsed.get('message', '')))}</i>\n\n"
            "Попробуй написать иначе, например:\n"
            "<code>Поел в кафе 45000 сум</code>",
            parse_mode="HTML",
        )
        return

    await show_confirmation(message, state, parsed)


async def show_confirmation(message: Message, state: FSMContext, parsed: dict) -> None:
    """Карточка подтверждения распознанной операции — одна для текста и голоса. Возврат долга (debt_return) —
    карточка возврата; отказ — карточка с причиной, без кнопок и без состояния."""
    op_type = parsed.get("type")
    if op_type == "debt_return":
        text, can_save = await debt_return_card(message.from_user.id, parsed)
        if not can_save:
            await message.answer(text, parse_mode="HTML")
            return
    else:
        text = format_confirmation_text(parsed)

    # Сохраняем распознанные данные в FSM
    await state.set_state(TransactionConfirm.waiting_confirm)
    await state.update_data(parsed=parsed)

    item_type = "transaction" if op_type in ("expense", "income") else "debt"
    await message.answer(text, parse_mode="HTML", reply_markup=confirm_keyboard(item_type))


@router.callback_query(TransactionConfirm.waiting_confirm, F.data.startswith("confirm:"))
async def handle_confirm(callback: CallbackQuery, state: FSMContext):
    action = callback.data.split(":")[1]  # save / edit / cancel
    data = await state.get_data()
    parsed = data.get("parsed", {})

    if action == "cancel":
        await state.clear()
        await callback.message.edit_text("❌ Операция отменена.")
        return

    if action == "save":
        await state.clear()
        user_id = callback.from_user.id

        async with async_session_maker() as session:
            repo = TransactionRepository(session)
            op_type = parsed.get("type")

            if op_type in ("expense", "income"):
                date_str = parsed.get("date", now_tashkent().strftime("%Y-%m-%d"))
                try:
                    date = datetime.strptime(date_str, "%Y-%m-%d")
                except ValueError:
                    date = now_tashkent()

                tx = await repo.create(
                    user_id=user_id,
                    type=op_type,
                    amount=parsed.get("amount", 0),
                    currency="UZS",
                    category=parsed.get("category"),
                    description=parsed.get("description"),
                    source=parsed.get("source"),
                    date=date,
                )
                await callback.message.edit_text(
                    f"✅ Записано! (ID: #{tx.id})\n\n"
                    + format_confirmation_text(parsed),
                    parse_mode="HTML",
                )
            elif op_type in ("debt_gave", "debt_received"):
                # Долги обрабатывает debt handler
                await save_debt_from_parsed(callback, parsed)
                return
            elif op_type == "debt_return":
                await save_debt_return(callback, parsed)
                return

        return

    if action == "edit":
        await callback.message.edit_text(
            "✏️ Что хочешь изменить? Напиши исправленный текст операции:",
            parse_mode="HTML",
        )
        await state.set_state(TransactionConfirm.editing_field)


@router.message(TransactionConfirm.editing_field, F.text)  # стикер или фото не сбрасывают правку
async def handle_edit(message: Message, state: FSMContext):
    """Пользователь переписал операцию — парсим заново."""
    await state.clear()
    await handle_text_message(message, state)


def _history_period_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📅 Сегодня", callback_data="hist:today"),
        InlineKeyboardButton(text="📆 7 дней", callback_data="hist:week"),
        InlineKeyboardButton(text="🗓 Месяц", callback_data="hist:month"),
    ]])


@router.message(Command("history"))
@router.message(F.text == "📋 История")
async def cmd_history(message: Message):
    await message.answer(
        "📋 <b>История операций</b>\n\nВыбери период:",
        parse_mode="HTML",
        reply_markup=_history_period_keyboard(),
    )


@router.callback_query(F.data.startswith("hist:"))
async def handle_history_period(callback: CallbackQuery):
    period = callback.data.split(":")[1]
    user_id = callback.from_user.id
    now = now_tashkent()

    if period == "today":
        date_from = now.replace(hour=0, minute=0, second=0, microsecond=0)
        date_to = now
        label = "Сегодня"
    elif period == "week":
        date_from = (now - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
        date_to = now
        label = "7 дней"
    else:  # month
        date_from = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        date_to = now
        label = "Этот месяц"

    async with async_session_maker() as session:
        repo = TransactionRepository(session)
        transactions = await repo.get_all(user_id, limit=200, date_from=date_from, date_to=date_to)

    if not transactions:
        await callback.message.edit_text(
            f"📭 За период «{label}» операций нет.",
            reply_markup=_history_period_keyboard(),
        )
        await callback.answer()
        return

    total_income = sum(tx.amount for tx in transactions if tx.type == "income")
    total_expense = sum(tx.amount for tx in transactions if tx.type == "expense")

    lines = [f"📋 <b>История — {label}</b>\n"]
    if total_income:
        lines.append(f"📥 Доходы: <b>{total_income:,.0f} UZS</b>")
    if total_expense:
        lines.append(f"📤 Расходы: <b>{total_expense:,.0f} UZS</b>")
    lines.append("")

    for tx in transactions[:20]:
        icon = "📥" if tx.type == "income" else "📤"
        date_str = tx.date.strftime("%d.%m")
        lines.append(
            f"{icon} {date_str} | <b>{tx.amount:,.0f} {escape(tx.currency)}</b> | "
            f"{escape(tx.category or tx.description or '—')}"
        )

    if len(transactions) > 20:
        lines.append(f"\n<i>...и ещё {len(transactions) - 20} операций</i>")

    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=_history_period_keyboard(),
    )
    await callback.answer()
