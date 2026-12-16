"""
Middleware для логирования всех входящих сообщений от пользователей в БД.
Сохраняет текст, фото, стикеры, документы, видео, голосовые, анимации.
"""
import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from db.base import async_session_maker
from db.models.bot_message import BotMessage

logger = logging.getLogger(__name__)


def _detect_type_and_content(message: Message) -> tuple[str, str | None]:
    """Определяет тип сообщения и его содержимое (текст или file_id)."""
    if message.text:
        return "text", message.text
    if message.photo:
        return "photo", message.photo[-1].file_id
    if message.sticker:
        return "sticker", message.sticker.file_id
    if message.document:
        return "document", message.document.file_id
    if message.video:
        return "video", message.video.file_id
    if message.voice:
        return "voice", message.voice.file_id
    if message.animation:
        return "animation", message.animation.file_id
    if message.video_note:
        return "video_note", message.video_note.file_id
    if message.audio:
        return "audio", message.audio.file_id
    if message.location:
        return "location", f"{message.location.latitude},{message.location.longitude}"
    if message.contact:
        # Не логируем реальный номер — он уже есть в users.phone
        # Дублирование в bot_messages создаёт лишнюю поверхность при утечке БД
        return "contact", "[PHONE REDACTED]"
    return "other", None


class MessageLoggerMiddleware(BaseMiddleware):
    """Логирует каждое входящее сообщение и обновляет last_seen_at."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message) and event.from_user:
            msg_type, content = _detect_type_and_content(event)
            user_id = event.from_user.id
            try:
                async with async_session_maker() as session:
                    from db.repositories.user_repo import UserRepository
                    repo = UserRepository(session)
                    # Обновляем last_seen_at и снимаем флаг блокировки
                    await repo.mark_last_seen(user_id)
                    # Логируем сообщение
                    session.add(BotMessage(
                        user_id=user_id,
                        message_id=event.message_id,
                        message_type=msg_type,
                        content=content,
                    ))
                    await session.commit()
            except Exception:
                logger.exception("MessageLoggerMiddleware: failed to save message")

        return await handler(event, data)
