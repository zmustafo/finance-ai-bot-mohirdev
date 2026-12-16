"""
Session tracking API.
POST /api/session/start  — открыл мини-апп
POST /api/session/ping   — активен (каждые 15 сек)
POST /api/session/end    — закрыл мини-апп (поддерживает sendBeacon)

Для sendBeacon init_data передаётся как query param т.к.
sendBeacon не поддерживает кастомные заголовки.
"""
import json
from urllib.parse import parse_qsl, unquote

from fastapi import APIRouter, Depends, Query, Request, Header
from pydantic import BaseModel
from sqlalchemy import update, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id, _verify_telegram_data
from core.utils.tz import now_tashkent
from db.models.user_session import UserSession
from db.models.user import User

router = APIRouter()


class SessionStartBody(BaseModel):
    entry_page: str = "dashboard"


@router.post("/start")
async def session_start(
    body: SessionStartBody,
    user_id: int = Depends(get_owner_id),
    db: AsyncSession = Depends(get_db),
):
    now = now_tashkent()
    # Закрываем незакрытые сессии этого пользователя
    await db.execute(text(f"""
        UPDATE user_sessions
        SET ended_at = '{now.isoformat()}',
            duration_sec = GREATEST(0, EXTRACT(EPOCH FROM (last_ping_at - started_at))::INT)
        WHERE user_id = {user_id} AND ended_at IS NULL
          AND started_at < '{now.isoformat()}'::TIMESTAMP - INTERVAL '1 second'
    """))
    # Обновляем last_seen_at
    await db.execute(
        update(User).where(User.telegram_id == user_id)
        .values(last_seen_at=now, is_bot_blocked=False)
    )
    session = UserSession(
        user_id=user_id, started_at=now,
        last_ping_at=now, entry_page=body.entry_page,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {"session_id": session.id}


@router.post("/ping")
async def session_ping(
    session_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    now = now_tashkent()
    await db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.user_id == user_id)
        .values(last_ping_at=now)
    )
    # Обновляем last_seen_at пользователя — ключевое для онлайн-статуса
    await db.execute(
        update(User).where(User.telegram_id == user_id)
        .values(last_seen_at=now, is_bot_blocked=False)
    )
    await db.commit()
    return {"ok": True}


@router.post("/end")
async def session_end(
    request: Request,
    session_id: int = Query(...),
    # init_data как query param — для sendBeacon (не поддерживает заголовки)
    init_data: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    # Стандартный заголовок — для обычных fetch запросов
    x_telegram_init_data: str | None = Header(default=None),
):
    """
    Закрытие сессии.
    Вызывается мгновенно через navigator.sendBeacon при закрытии вкладки.
    sendBeacon не поддерживает заголовки — initData идёт как ?init_data=...
    """
    # Определяем источник initData
    raw_init = x_telegram_init_data or init_data
    if not raw_init:
        return {"ok": False, "reason": "no auth"}

    user_id = _verify_telegram_data(raw_init)
    if not user_id:
        return {"ok": False, "reason": "invalid auth"}

    now = now_tashkent()
    result = await db.execute(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
        )
    )
    s = result.scalar_one_or_none()
    if s and s.ended_at is None:
        duration = max(0, int((now - s.started_at).total_seconds()))
        await db.execute(
            update(UserSession)
            .where(UserSession.id == session_id)
            .values(ended_at=now, duration_sec=duration)
        )
        await db.commit()
    return {"ok": True}
