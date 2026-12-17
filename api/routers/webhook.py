import hmac
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from aiogram.types import Update
from fastapi import APIRouter, Header, HTTPException, Request

from config.settings import settings
from core.utils.safe_send import _mark_blocked

logger = logging.getLogger(__name__)

router = APIRouter()

_bot: Bot | None = None
_dp = None


def set_bot_and_dp(bot: Bot, dp):
    global _bot, _dp
    _bot = bot
    _dp = dp


def _secret_matches(header: str | None) -> bool:
    """Telegram присылает секрет из set_webhook(secret_token=...) в заголовке; сравнение за постоянное время."""
    expected = settings.webhook_secret
    return bool(expected and header) and hmac.compare_digest(header.encode(), expected.encode())


@router.post("")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    if not _secret_matches(x_telegram_bot_api_secret_token):
        raise HTTPException(status_code=403, detail="Forbidden")

    if _bot is None or _dp is None:
        raise HTTPException(status_code=503, detail="Bot not initialized")

    body = await request.json()
    update = Update.model_validate(body)

    try:
        await _dp.feed_update(_bot, update)
    except TelegramForbiddenError:
        # Пользователь заблокировал бота — фиксируем в БД, возвращаем 200
        # (Telegram перестанет слать обновления сам, но ошибка не должна быть 500)
        user_id = None
        if update.message and update.message.from_user:
            user_id = update.message.from_user.id
        elif update.callback_query and update.callback_query.from_user:
            user_id = update.callback_query.from_user.id
        if user_id:
            await _mark_blocked(user_id)
            logger.info("User %d blocked bot — marked in DB", user_id)
    except TelegramBadRequest as e:
        logger.warning("TelegramBadRequest in webhook: %s", e)
    except Exception as e:
        # Логируем но не падаем — Telegram должен получить 200 иначе будет retry
        logger.error("Webhook handler error: %s", e, exc_info=True)

    return {"ok": True}
