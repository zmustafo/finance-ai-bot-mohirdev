"""
Утилиты для работы с временной зоной Ташкента (UTC+5).
Используйте now_tashkent() вместо datetime.now() или datetime.utcnow() везде в проекте.
"""
from datetime import datetime, date
from zoneinfo import ZoneInfo

TASHKENT_TZ = ZoneInfo("Asia/Tashkent")


def now_tashkent() -> datetime:
    """Возвращает текущее время в часовом поясе Ташкента (UTC+5).
    Возвращает naive datetime (без tzinfo) — совместимо с колонками DateTime в PostgreSQL."""
    return datetime.now(TASHKENT_TZ).replace(tzinfo=None)


def today_tashkent() -> date:
    """Возвращает текущую дату в часовом поясе Ташкента."""
    return datetime.now(TASHKENT_TZ).date()
