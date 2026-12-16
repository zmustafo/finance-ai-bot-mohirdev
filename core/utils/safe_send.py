"""
safe_send — обёртка над bot.send_message/send_photo.
Автоматически фиксирует в БД если пользователь заблокировал бота.

Использование:
    from core.utils.safe_send import safe_send
    await safe_send(bot, user_id, text="Привет!")
"""
import logging
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

logger = logging.getLogger(__name__)


async def safe_send(
    bot: Bot,
    user_id: int,
    text: str | None = None,
    photo=None,
    caption: str | None = None,
    reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
    parse_mode: str = "HTML",
) -> bool:
    """
    Отправляет сообщение пользователю.
    Если пользователь заблокировал бота — помечает в БД и возвращает False.
    Возвращает True при успехе.
    """
    try:
        if photo is not None:
            await bot.send_photo(
                chat_id=user_id,
                photo=photo,
                caption=caption,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
            )
        else:
            await bot.send_message(
                chat_id=user_id,
                text=text or "",
                parse_mode=parse_mode,
                reply_markup=reply_markup,
            )
        return True

    except TelegramForbiddenError:
        # Пользователь заблокировал бота
        logger.info("User %d blocked the bot — marking in DB", user_id)
        await _mark_blocked(user_id)
        return False

    except TelegramBadRequest as e:
        logger.warning("Bad request sending to %d: %s", user_id, e)
        return False

    except Exception as e:
        logger.error("Failed to send to %d: %s", user_id, e)
        return False


async def _mark_blocked(user_id: int) -> None:
    try:
        from db.base import async_session_maker
        from db.repositories.user_repo import UserRepository
        async with async_session_maker() as session:
            repo = UserRepository(session)
            await repo.mark_bot_blocked(user_id)
    except Exception as e:
        logger.error("Failed to mark user %d as blocked: %s", user_id, e)
