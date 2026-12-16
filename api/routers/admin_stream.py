"""
SSE (Server-Sent Events) для admin панели.
GET /api/admin/stream — пуш данных каждые 2 секунды.
"""
import asyncio
import json

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse

from api.routers.admin import _verify_token, _NOW_TZ, _ONLINE_MIN, _SESSION_PING_SEC
from config.settings import settings
from core.utils.tz import now_tashkent
from db.base import async_session_maker
from sqlalchemy import text

router = APIRouter()


async def _get_realtime_data() -> dict:
    now = now_tashkent()
    async with async_session_maker() as db:
        online_raw = (await db.execute(text(f"""
            SELECT DISTINCT ON (u.telegram_id)
                u.telegram_id, u.first_name, u.username,
                u.last_seen_at,
                CASE WHEN s.last_ping_at IS NOT NULL THEN 'miniapp' ELSE 'bot' END as source,
                s.started_at as session_start
            FROM users u
            LEFT JOIN user_sessions s ON s.user_id = u.telegram_id
                AND s.ended_at IS NULL
                AND s.last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
            WHERE u.last_seen_at >= {_NOW_TZ} - INTERVAL '{_ONLINE_MIN} minutes'
               OR (s.last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
                   AND s.ended_at IS NULL)
            ORDER BY u.telegram_id, u.last_seen_at DESC NULLS LAST
        """))).fetchall()

        cnt = (await db.execute(text(f"""
            SELECT COUNT(DISTINCT u.telegram_id)
            FROM users u
            LEFT JOIN user_sessions s ON s.user_id = u.telegram_id
                AND s.ended_at IS NULL
                AND s.last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
            WHERE u.last_seen_at >= {_NOW_TZ} - INTERVAL '{_ONLINE_MIN} minutes'
               OR (s.last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
                   AND s.ended_at IS NULL)
        """))).scalar()

        tx_ev = (await db.execute(text(f"""
            SELECT 'transaction' as type, t.created_at as ts, t.user_id,
                   u.first_name, u.username, t.type as subtype, t.category
            FROM transactions t LEFT JOIN users u ON u.telegram_id=t.user_id
            WHERE t.created_at >= {_NOW_TZ} - INTERVAL '2 hours' AND t.is_active=true
            ORDER BY t.created_at DESC LIMIT 15
        """))).fetchall()

        nu_ev = (await db.execute(text(f"""
            SELECT 'new_user' as type, created_at as ts, telegram_id as user_id,
                   first_name, username,
                   CASE WHEN is_registered THEN 'registered' ELSE 'started' END as subtype
            FROM users WHERE created_at >= {_NOW_TZ} - INTERVAL '2 hours'
            ORDER BY created_at DESC LIMIT 10
        """))).fetchall()

        ai_ev = (await db.execute(text(f"""
            SELECT 'ai_chat' as type, cm.created_at as ts, cm.user_id,
                   u.first_name, u.username, 'message' as subtype
            FROM chat_messages cm LEFT JOIN users u ON u.telegram_id=cm.user_id
            WHERE cm.created_at >= {_NOW_TZ} - INTERVAL '2 hours'
              AND cm.role='user' AND cm.is_active=true
            ORDER BY cm.created_at DESC LIMIT 10
        """))).fetchall()

    def iso(v): return v.isoformat() if v else None

    events = []
    for r in tx_ev:
        events.append({"type":"transaction","ts":iso(r.ts),"user_id":r.user_id,
                        "name":r.first_name or f"User {r.user_id}","username":r.username,
                        "subtype":r.subtype,"detail":r.category or ""})
    for r in nu_ev:
        events.append({"type":"new_user","ts":iso(r.ts),"user_id":r.user_id,
                        "name":r.first_name or f"User {r.user_id}","username":r.username,
                        "subtype":r.subtype,"detail":""})
    for r in ai_ev:
        events.append({"type":"ai_chat","ts":iso(r.ts),"user_id":r.user_id,
                        "name":r.first_name or f"User {r.user_id}","username":r.username,
                        "subtype":"message","detail":""})
    events.sort(key=lambda e: e["ts"] or "", reverse=True)

    return {
        "online_count": int(cnt or 0),
        "online_users": [
            {"telegram_id": r.telegram_id,
             "name": r.first_name or f"User {r.telegram_id}",
             "username": r.username,
             "last_seen_at": iso(r.last_seen_at),
             "source": r.source,
             "session_start": iso(r.session_start)}
            for r in online_raw
        ],
        "events": events[:30],
    }


@router.get("/stream")
async def admin_sse(authorization: str | None = Header(default=None)):
    """SSE endpoint — пуш каждые 2 секунды."""
    if not settings.admin_password:
        raise HTTPException(status_code=503)
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401)
    if not _verify_token(authorization[7:]):
        raise HTTPException(status_code=401)

    async def generate():
        try:
            while True:
                try:
                    data = await _get_realtime_data()
                    yield f"data: {json.dumps(data)}\n\n"
                except Exception as e:
                    yield f"data: {json.dumps({'error': str(e)})}\n\n"
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
