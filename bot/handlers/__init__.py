from aiogram import Router

from bot.handlers import credits, debts, photo, reports, start, transactions, voice


def get_main_router() -> Router:
    router = Router()
    router.include_router(start.router)
    router.include_router(reports.router)
    router.include_router(debts.router)
    router.include_router(credits.router)
    router.include_router(photo.router)
    router.include_router(voice.router)   # голосовой ввод — до текста
    # transactions last — catches all text
    router.include_router(transactions.router)
    return router
