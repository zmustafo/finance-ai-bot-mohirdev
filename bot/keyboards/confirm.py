from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def confirm_keyboard(item_type: str = "transaction") -> InlineKeyboardMarkup:
    """Карточка подтверждения: Записать / Изменить / Отмена."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Записать", callback_data=f"confirm:save:{item_type}"),
            InlineKeyboardButton(text="✏️ Изменить", callback_data=f"confirm:edit:{item_type}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data=f"confirm:cancel:{item_type}"),
        ]
    ])


def person_list_keyboard(persons: list) -> InlineKeyboardMarkup:
    """Список людей с кнопками."""
    buttons = []
    for idx, person in enumerate(persons):
        name = person["person_name"]
        they_owe = sum(person["they_owe"].values())
        i_owe = sum(person["i_owe"].values())
        net = they_owe - i_owe
        sign = "📥" if net >= 0 else "📤"
        buttons.append([
            InlineKeyboardButton(
                text=f"{sign} {name} | {abs(net):,.0f}",
                callback_data=f"person:view:{idx}",
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def person_action_keyboard(idx: int) -> InlineKeyboardMarkup:
    """Действия с человеком: Приход / Расход / Назад."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📥 Приход", callback_data=f"person:income:{idx}"),
            InlineKeyboardButton(text="📤 Расход", callback_data=f"person:expense:{idx}"),
        ],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="person:list")],
    ])


def credit_list_keyboard(credits: list) -> InlineKeyboardMarkup:
    buttons = []
    for c in credits:
        buttons.append([
            InlineKeyboardButton(
                text=f"🏦 {c.bank_name} | {c.remaining_amount:,.0f} {c.currency}",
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


_PERSON_CANCEL = InlineKeyboardButton(text="❌ Отмена", callback_data="pdebt:cancel")


def person_cancel_keyboard() -> InlineKeyboardMarkup:
    """«Приход» и «Расход», шаг суммы: только «Отмена»."""
    return InlineKeyboardMarkup(inline_keyboard=[[_PERSON_CANCEL]])


def person_currency_keyboard(currencies: list[str]) -> InlineKeyboardMarkup:
    """«Приход» и «Расход», шаг валюты: валюты в данном порядке и «Отмена». Префикс pdebt:, не person:
    (там третья часть — номер человека)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=code, callback_data=f"pdebt:cur:{code}") for code in currencies],
        [_PERSON_CANCEL],
    ])
