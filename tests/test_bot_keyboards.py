"""Клавиатуры бота: суммы на кнопках — format_amount, без округления до целых (C3)."""
from decimal import Decimal
from types import SimpleNamespace

from bot.keyboards.confirm import credit_list_keyboard


def test_credit_button_amount_not_rounded():
    credit = SimpleNamespace(id=1, bank_name="Банк", remaining_amount=Decimal("1500.50"), currency="UZS")

    [[button]] = credit_list_keyboard([credit]).inline_keyboard

    assert button.text == "🏦 Банк | 1,500.50 UZS"
