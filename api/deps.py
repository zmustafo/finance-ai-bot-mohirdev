import hashlib
import hmac
import json
import time
from typing import AsyncGenerator
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import settings
from core.security import ids as IDS
from core.services.debts import DebtServiceError, NotFoundError, NotLinkedError
from db.base import async_session_maker
from db.repositories.user_repo import UserRepository

# initData считается устаревшим через 24 часа (86400 сек).
# Telegram рекомендует ≤1 ч для чувствительных операций, 24 ч — разумный компромисс для UX.
_AUTH_DATE_MAX_AGE_SEC = 86_400


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        yield session


# 404 по договору API (раздел 2) — одна строка: «не найдено», «чужая» и «уже снята» экран не различает
NOT_FOUND = "Долг не найден"


async def call_debt_service(call, db: AsyncSession, **params):
    """Действие сервиса долгов из маршрута: «не найдено» или «уже снята» — 404 NOT_FOUND, другой отказ — 409 с текстом
    сервиса. NotLinkedError — не отказ: операцию без связей маршрут ловит сам и правит прежним путём."""
    try:
        return await call(db, **params)
    except NotLinkedError:
        raise
    except NotFoundError:
        raise HTTPException(status_code=404, detail=NOT_FOUND) from None
    except DebtServiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


def _verify_telegram_data(init_data: str, max_age_sec: int | None = _AUTH_DATE_MAX_AGE_SEC) -> int | None:
    """
    Проверяет подпись Telegram WebApp initData.
    Возвращает user_id если подпись верна И не устарела, иначе None.
    max_age_sec=None — только подпись, без срока: так устаревшая подпись отличается от неверной.
    https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

    БЕЗ проверки auth_date атакующий, перехвативший заголовок X-Telegram-Init-Data
    через DevTools, может использовать его вечно. Эта проверка закрывает уязвимость.
    """
    try:
        vals = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = vals.pop("hash", None)
        if not received_hash:
            return None

        # ── Проверка свежести токена ──────────────────────────────────────────
        auth_date_raw = vals.get("auth_date")
        if not auth_date_raw:
            return None  # отсутствие auth_date — нарушение протокола

        try:
            auth_date = int(auth_date_raw)
        except ValueError:
            return None

        age = int(time.time()) - auth_date
        if max_age_sec is not None and (age < 0 or age > max_age_sec):
            # Токен из будущего или старше 24 ч → отклоняем
            return None

        # ── Проверка подписи HMAC-SHA256 ─────────────────────────────────────
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(vals.items()))

        # secret_key = HMAC-SHA256("WebAppData", bot_token)
        secret_key = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
        # hash = HMAC-SHA256(secret_key, data_check_string)
        computed = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

        if not hmac.compare_digest(computed, received_hash):
            return None

        user = json.loads(vals.get("user", "{}"))
        return int(user["id"]) if user.get("id") else None
    except Exception:
        return None


def client_ip(request: Request) -> str:
    """Адрес клиента для лимитов, IDS и списка адресов админки — одна функция на весь сервис.

    Это адрес соединения. За доверенным прокси его подставляет uvicorn из X-Forwarded-For
    (настройка FORWARDED_ALLOW_IPS, `main.py`); сам заголовок здесь не читаем: его задаёт клиент.
    """
    return request.client.host if request.client else "unknown"


async def get_owner_id(
    request: Request,
    x_telegram_init_data: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> int:
    """
    Dependency для всех API роутеров.
    IDS: считаем auth failure только если initData передан, но невалиден.
    Если initData вообще не передан — просто 401, без счётчика IDS
    (это обычный браузер без Telegram, не атака).
    """
    if x_telegram_init_data:
        user_id = _verify_telegram_data(x_telegram_init_data)
        if user_id is None:
            # Неверная подпись — считаем как атаку; верная, но старше суток (Mini App открыт давно) — просто 401
            if _verify_telegram_data(x_telegram_init_data, max_age_sec=None) is None:
                IDS.record_auth_failure(client_ip(request))
            raise HTTPException(status_code=401, detail="Unauthorized")
    else:
        # initData не передан вообще — просто браузер, не считаем в IDS; DEBUG вход не открывает
        raise HTTPException(status_code=401, detail="Unauthorized")

    repo = UserRepository(db)
    if not await repo.is_registered(user_id):
        raise HTTPException(status_code=401, detail="Unauthorized")

    return user_id
