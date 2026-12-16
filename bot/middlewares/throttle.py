"""
Throttle middleware — ограничивает частоту AI-запросов в боте.
"""
import time
import logging
from collections import defaultdict
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject, Update

logger = logging.getLogger(__name__)

_AI_MIN_INTERVAL_SEC = 2.0
_last_ai_call: dict[int, float] = defaultdict(float)

_MENU_TEXTS = {"📊 Отчёт", "📋 История", "🤝 Долги", "🏦 Кредиты", "❓ Помощь"}


class ThrottleMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # Достаём Message из Update (middleware работает на уровне dp.message)
        msg: Message | None = None
        if isinstance(event, Message):
            msg = event
        elif isinstance(event, Update) and event.message:
            msg = event.message

        if msg is None or msg.from_user is None:
            return await handler(event, data)

        user_id = msg.from_user.id

        # Команды, кнопки меню, контакты — без ограничений
        if (msg.text and msg.text.startswith("/")) \
                or msg.text in _MENU_TEXTS \
                or msg.contact is not None:
            return await handler(event, data)

        # Throttle только для текста и фото
        if msg.text or msg.photo:
            now = time.monotonic()
            elapsed = now - _last_ai_call[user_id]
            if elapsed < _AI_MIN_INTERVAL_SEC:
                try:
                    await msg.answer(f"⏳ Подожди {_AI_MIN_INTERVAL_SEC - elapsed:.0f} сек.")
                except Exception:
                    pass
                return
            _last_ai_call[user_id] = now

        return await handler(event, data)
