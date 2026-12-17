"""Общее для тестов: вымышленные настройки, клиент API и initData, подписанный тестовым токеном.

Настройки задаются до импорта приложения: тесты не читают .env, не ходят в сеть и не трогают базу.
"""
import hashlib
import hmac
import json
import os
import time
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import urlencode

TEST_BOT_TOKEN = "123:test-token"
os.environ.update({
    "BOT_TOKEN": TEST_BOT_TOKEN,
    "ANTHROPIC_API_KEY": "test-key",
    "DATABASE_URL": "postgresql+asyncpg://postgres@127.0.0.1:5432/finance_test",
    "DEBUG": "false",
    "WEBHOOK_URL": "",
    "WEBHOOK_SECRET": "",
    "ADMIN_ALLOWED_IPS": "",
    "ADMIN_SLUG": "",
    "ADMIN_PASSWORD": "",
    "FORWARDED_ALLOW_IPS": "",
    "MINI_APP_URL": "",
    "YANDEX_STT_API_KEY": "",
    "DB_ENCRYPTION_KEY": "",
})

import httpx  # noqa: E402
import pytest  # noqa: E402

from api import main as api_main  # noqa: E402
from api.deps import get_db  # noqa: E402
from core.security import ids as IDS  # noqa: E402

CLIENT_IP = "203.0.113.10"  # адреса из диапазонов для документации (RFC 5737)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def clean_state():
    """Каждый тест начинает с пустой памятью IDS и лимита и без подмен зависимостей."""
    def clean():
        for store in (IDS._auth_failures, IDS._blocked_ips, IDS._scan_hits, api_main._rate_store):
            store.clear()
        IDS._next_sweep = 0.0
        api_main._next_rate_sweep = 0.0
        api_main.app.dependency_overrides.clear()

    clean()
    yield
    clean()


@pytest.fixture
def make_client():
    """Клиент API: запросы приходят с адреса ip, как от соединения с этого адреса."""
    def make(ip: str = CLIENT_IP, app=None) -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=app or api_main.app, client=(ip, 50000))
        return httpx.AsyncClient(transport=transport, base_url="http://test")
    return make


def sign_init_data(user_id: int = 42, auth_date: int | None = None) -> str:
    """initData по алгоритму из документации Telegram, подписанный тестовым токеном бота.

    auth_date — когда Telegram выдал подпись; по умолчанию сейчас.
    """
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "test-query",
        "user": json.dumps({"id": user_id, "first_name": "Test"}),
    }
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", TEST_BOT_TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture
def init_data():
    return sign_init_data()


@pytest.fixture
def no_db():
    """Подмена базы для запросов, которым база не нужна: любое обращение к ней — ошибка теста."""
    db = MagicMock()
    db.execute = AsyncMock(side_effect=AssertionError("запрос не должен обращаться к базе"))
    api_main.app.dependency_overrides[get_db] = lambda: db
    return db
