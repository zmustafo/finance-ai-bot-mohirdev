from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, WebAppInfo

# Тексты кнопок меню: не разбираются как операция и не попадают в шаги долгов
MENU_TEXTS = {"📊 Отчёт", "📋 История", "🤝 Долги", "🏦 Кредиты", "❓ Помощь"}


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
