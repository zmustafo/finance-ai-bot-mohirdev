import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import get_main_router
from bot.middlewares.auth import RegistrationMiddleware
from bot.middlewares.message_logger import MessageLoggerMiddleware
from bot.middlewares.throttle import ThrottleMiddleware
from bot.schedulers.daily_pulse import create_scheduler
from config.settings import settings

logger = logging.getLogger(__name__)


async def create_bot() -> tuple[Bot, Dispatcher]:
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    # Middleware (порядок важен: auth → throttle → logger)
    dp.update.middleware(RegistrationMiddleware())
    dp.message.middleware(ThrottleMiddleware())
    dp.message.middleware(MessageLoggerMiddleware())

    # Routers
    dp.include_router(get_main_router())

    return bot, dp


async def run_polling():
    logging.basicConfig(level=logging.INFO)
    bot, dp = await create_bot()
    await bot.delete_webhook(drop_pending_updates=True)

    scheduler = create_scheduler(bot)
    scheduler.start()
    logger.info("Daily pulse scheduler started.")

    logger.info("Starting bot in polling mode...")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler.shutdown(wait=False)
