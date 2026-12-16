"""
Модульный реестр Bot-инстанса.
set_bot() вызывается при старте (main.py).
get_bot() используется из API-роутеров для отправки файлов пользователям.
"""
from __future__ import annotations

from aiogram import Bot

_bot: Bot | None = None


def set_bot(bot: Bot) -> None:
    global _bot
    _bot = bot


def get_bot() -> Bot:
    if _bot is None:
        raise RuntimeError("Bot not initialized. Call set_bot() at startup.")
    return _bot
