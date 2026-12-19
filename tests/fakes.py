"""Подмены для тестов обработчиков бота и планировщиков: без Telegram, Яндекса и базы."""
import io
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from bot.handlers import voice
from bot.schedulers import budget_alerts
from config.settings import settings


@asynccontextmanager
async def fake_session():
    """Вместо async_session_maker: сессия не нужна, репозитории подменены."""
    yield MagicMock()


def voice_message() -> MagicMock:
    """Голосовое сообщение: файл скачивается, ответы бота копятся в message.answer."""
    message = MagicMock()
    message.chat.do = AsyncMock()
    message.answer = AsyncMock()
    message.bot.get_file = AsyncMock(return_value=SimpleNamespace(file_path="voice.ogg"))
    message.bot.download_file = AsyncMock(return_value=io.BytesIO(b"audio"))
    return message


async def run_voice(monkeypatch, recognized: str, parsed: dict) -> MagicMock:
    """Обрабатывает голосовое сообщение: распознавание возвращает recognized, разбор — parsed."""
    monkeypatch.setattr(settings, "yandex_stt_api_key", "test-key")
    monkeypatch.setattr(voice, "_stt", AsyncMock(return_value=recognized))
    monkeypatch.setattr(voice, "parse_text", AsyncMock(return_value=parsed))
    monkeypatch.setattr(voice, "open_debt_names", AsyncMock(return_value=[]))  # имена долгов — без базы
    message = voice_message()
    await voice.handle_voice_message(message, AsyncMock())
    return message


async def run_budget_alerts(monkeypatch, category: str) -> AsyncMock:
    """Проверка бюджетов: у пользователя 42 расход 150 при лимите 100 в категории category."""
    budget = SimpleNamespace(
        id=7, user_id=42, category=category, limit_amount=100,
        alerted_80_month=None, alerted_100_month=None,
    )
    budget_repo = SimpleNamespace(
        get_all_users_budgets=AsyncMock(return_value=[budget]), update_alert_flag=AsyncMock()
    )
    tx_repo = SimpleNamespace(get_category_stats=AsyncMock(return_value=[{"category": category, "total": 150.0}]))
    send = AsyncMock()
    monkeypatch.setattr(budget_alerts, "async_session_maker", fake_session)
    monkeypatch.setattr(budget_alerts, "BudgetRepository", lambda session: budget_repo)
    monkeypatch.setattr(budget_alerts, "TransactionRepository", lambda session: tx_repo)
    monkeypatch.setattr(budget_alerts, "safe_send", send)
    await budget_alerts.check_budget_alerts(MagicMock())
    return send
