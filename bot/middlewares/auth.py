from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update

from db.base import async_session_maker
from db.repositories.user_repo import UserRepository

# Callback data values that must be reachable BEFORE registration
_REGISTRATION_CALLBACKS = {"reg_lang_ru", "reg_lang_uz"}


class RegistrationMiddleware(BaseMiddleware):
    """
    Пропускает только зарегистрированных пользователей.
    Исключения: команда /start, передача контакта и колбэки выбора языка.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if not user:
            return await handler(event, data)

        update: Update = event  # event IS the Update in dp.update.middleware()
        msg: Message | None = update.message if isinstance(update, Update) else None
        cbq: CallbackQuery | None = update.callback_query if isinstance(update, Update) else None

        # Всегда пропускаем /start и отправку контакта
        if msg:
            if msg.text and msg.text.startswith("/start"):
                return await handler(event, data)
            if msg.contact:
                return await handler(event, data)

        # Пропускаем колбэки выбора языка при регистрации
        if cbq and cbq.data in _REGISTRATION_CALLBACKS:
            return await handler(event, data)

        # Проверяем регистрацию
        async with async_session_maker() as session:
            repo = UserRepository(session)
            registered = await repo.is_registered(user.id)  # True только если is_registered=True

        if registered:
            return await handler(event, data)

        # Не зарегистрирован — проверяем есть ли запись в БД (нажимал /start)
        async with async_session_maker() as session:
            repo = UserRepository(session)
            user_obj = await repo.get_by_telegram_id(user.id)

        if msg:
            if user_obj:
                # Был в боте но не завершил регистрацию — просим телефон
                lang = getattr(user_obj, 'lang', 'ru') or 'ru'
                phone_btn_text = "📱 Поделиться номером" if lang == 'ru' else "📱 Raqamni ulashish"
                ask_phone_text = (
                    "📱 Для завершения регистрации нажмите кнопку ниже и поделитесь номером телефона."
                    if lang == 'ru' else
                    "📱 Ro'yxatdan o'tishni yakunlash uchun quyidagi tugmani bosing va telefon raqamingizni ulashing."
                )
                from aiogram.types import KeyboardButton, ReplyKeyboardMarkup
                kb = ReplyKeyboardMarkup(
                    keyboard=[[KeyboardButton(text=phone_btn_text, request_contact=True)]],
                    resize_keyboard=True,
                    one_time_keyboard=True,
                )
                await msg.answer(ask_phone_text, reply_markup=kb)
            else:
                # Вообще новый — просим начать с /start
                await msg.answer("👋 Для начала работы введи /start")
        return
