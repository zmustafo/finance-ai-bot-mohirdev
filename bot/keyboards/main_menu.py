from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, WebAppInfo


def main_menu_keyboard(webapp_url: str = "") -> ReplyKeyboardMarkup:
    row = (
        [KeyboardButton(text="📱 Открыть приложение", web_app=WebAppInfo(url=webapp_url)), KeyboardButton(text="❓ Помощь")]
        if webapp_url else
        [KeyboardButton(text="❓ Помощь")]
    )
    return ReplyKeyboardMarkup(
        keyboard=[row],
        resize_keyboard=True,
        input_field_placeholder="Напиши о расходе или доходе...",
    )
