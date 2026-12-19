from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from core.ai.parser import format_amount


def confirm_keyboard(item_type: str = "transaction") -> InlineKeyboardMarkup:
    """Карточка подтверждения: Записать / Изменить / Отмена."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Записать", callback_data=f"confirm:save:{item_type}"),
            InlineKeyboardButton(text="✏️ Изменить", callback_data=f"confirm:edit:{item_type}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data=f"confirm:cancel:{item_type}"),
        ]
    ])


def person_list_keyboard(people: list, ver: str) -> InlineKeyboardMarkup:
    """Список людей (Person сервиса долгов): имя и остатки по валютам, без суммирования; кнопка несёт номер
    и метку списка ver."""
    buttons = []
    for idx, person in enumerate(people):
        totals = " · ".join(f"{'📥' if direction == 'they_owe' else '📤'} {format_amount(left, currency)}"
                            for (direction, currency), left in sorted(person.totals.items()) if left > 0)
        sign = "📤" if person.totals and all(d == "i_owe" for d, _ in person.totals) else "📥"
        buttons.append([InlineKeyboardButton(text=f"{sign} {person.name} | {totals or '0'}",
                                             callback_data=f"person:view:{idx}:{ver}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def person_action_keyboard(idx: int, ver: str, income: str = "📥 Приход", expense: str = "📤 Расход",
                           back: str = "◀️ Назад") -> InlineKeyboardMarkup:
    """Действия с человеком: Приход / Расход / Назад; номер и метка списка ver — как на кнопке списка; подписи —
    готовые строки на языке пользователя."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=income, callback_data=f"person:income:{idx}:{ver}"),
            InlineKeyboardButton(text=expense, callback_data=f"person:expense:{idx}:{ver}"),
        ],
        [InlineKeyboardButton(text=back, callback_data="person:list")],
    ])


def credit_list_keyboard(credits: list) -> InlineKeyboardMarkup:
    buttons = []
    for c in credits:
        buttons.append([
            InlineKeyboardButton(
                text=f"🏦 {c.bank_name} | {format_amount(c.remaining_amount, c.currency)}",
                callback_data=f"credit:view:{c.id}",
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def credit_action_keyboard(credit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Внести платёж", callback_data=f"credit:pay:{credit_id}")],
        [InlineKeyboardButton(text="📋 График платежей", callback_data=f"credit:schedule:{credit_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="credit:list")],
    ])


def _person_cancel(cancel: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=cancel, callback_data="pdebt:cancel")


def person_cancel_keyboard(cancel: str = "❌ Отмена") -> InlineKeyboardMarkup:
    """«Приход» и «Расход», шаг суммы: только «Отмена» (подпись — на языке пользователя)."""
    return InlineKeyboardMarkup(inline_keyboard=[[_person_cancel(cancel)]])


def person_currency_keyboard(currencies: list[str], cancel: str = "❌ Отмена") -> InlineKeyboardMarkup:
    """«Приход» и «Расход», шаг валюты: валюты в данном порядке и «Отмена». Префикс pdebt:, не person:
    (там третья часть — номер человека)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=code, callback_data=f"pdebt:cur:{code}") for code in currencies],
        [_person_cancel(cancel)],
    ])
