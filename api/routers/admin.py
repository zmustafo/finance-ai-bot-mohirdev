"""
Admin panel API.
TIMEZONE: last_seen_at хранится в UTC+5 (naive).
PostgreSQL NOW() возвращает UTC. Поэтому во всех SQL используем NOW() + INTERVAL '5 hours'.
В Python сравниваем с now_tashkent().
"""
import hashlib
import hmac
import json
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy import func, select, text, distinct

from config.settings import settings
from core.utils.tz import now_tashkent
from db.base import async_session_maker
from db.models.budget import Budget
from db.models.chat_message import ChatMessage
from db.models.credit import Credit
from db.models.debt import Debt
from db.models.deposit import Deposit
from db.models.goal import Goal
from db.models.saved_payment import SavedPayment
from db.models.transaction import Transaction
from db.models.user import User

router = APIRouter()

_TOKEN_TTL_HOURS = 12
_ONLINE_MIN = 3           # минуты — для пользователей бота (без мини-апп)
_SESSION_PING_SEC = 45    # секунды — таймаут пинга мини-аппа (пинг каждые 10 сек)
_NOW_TZ = "NOW() + INTERVAL '5 hours'"

def _make_token(username: str) -> str:
    payload = json.dumps({"u": username, "exp": time.time() + _TOKEN_TTL_HOURS * 3600})
    secret = (settings.admin_jwt_secret or settings.admin_password or "fallback").encode()
    sig = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
    import base64
    return base64.urlsafe_b64encode(f"{payload}|||{sig}".encode()).decode()


def _verify_token(token: str) -> str | None:
    try:
        import base64
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        payload_str, sig = raw.rsplit("|||", 1)
        secret = (settings.admin_jwt_secret or settings.admin_password or "fallback").encode()
        expected = hmac.new(secret, payload_str.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            return None
        payload = json.loads(payload_str)
        if payload["exp"] < time.time():
            return None
        return payload["u"]
    except Exception:
        return None


async def require_admin(authorization: str | None = Header(default=None)) -> str:
    if not settings.admin_password:
        raise HTTPException(status_code=503, detail="Admin panel is disabled")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization[7:]
    username = _verify_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return username


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
async def admin_login(body: LoginBody):
    if not settings.admin_password:
        raise HTTPException(status_code=503, detail="Admin panel is disabled")
    if body.username != settings.admin_username or body.password != settings.admin_password:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"token": _make_token(body.username), "expires_in": _TOKEN_TTL_HOURS * 3600}

# ── REALTIME ──────────────────────────────────────────────────────────────────

@router.get("/online")
async def admin_online(_: str = Depends(require_admin)):
    """
    Онлайн пользователи + лента событий.
    Используем _NOW_TZ для корректного сравнения с UTC+5 last_seen_at.
    """
    now = now_tashkent()

    async with async_session_maker() as session:
        # Кто онлайн:
        # - мини-апп: есть активная незакрытая сессия с недавним пингом
        #   (ended_at IS NULL гарантирует мгновенное исчезновение при sendBeacon)
        # - бот: last_seen_at свежий И пользователь НИКОГДА не открывал мини-апп
        #   (иначе он бы перешёл на мини-апп режим)
        online_raw = await session.execute(text(f"""
            SELECT DISTINCT ON (u.telegram_id)
                u.telegram_id, u.first_name, u.last_name, u.username,
                u.last_seen_at, u.is_registered,
                CASE
                    WHEN s.user_id IS NOT NULL THEN 'miniapp'
                    ELSE 'bot'
                END as source,
                s.started_at as session_start
            FROM users u
            LEFT JOIN user_sessions s ON s.user_id = u.telegram_id
                AND s.ended_at IS NULL
                AND s.last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
            WHERE
                s.user_id IS NOT NULL
                OR (
                    u.last_seen_at >= {_NOW_TZ} - INTERVAL '{_ONLINE_MIN} minutes'
                    AND NOT EXISTS (
                        SELECT 1 FROM user_sessions ss
                        WHERE ss.user_id = u.telegram_id
                    )
                )
            ORDER BY u.telegram_id, u.last_seen_at DESC NULLS LAST
            LIMIT 50
        """))

        online_count = (await session.execute(text(f"""
            SELECT COUNT(DISTINCT u.telegram_id)
            FROM users u
            LEFT JOIN user_sessions s ON s.user_id = u.telegram_id
                AND s.ended_at IS NULL
                AND s.last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
            WHERE
                s.user_id IS NOT NULL
                OR (
                    u.last_seen_at >= {_NOW_TZ} - INTERVAL '{_ONLINE_MIN} minutes'
                    AND NOT EXISTS (
                        SELECT 1 FROM user_sessions ss WHERE ss.user_id = u.telegram_id
                    )
                )
        """))).scalar()

        # Лента — транзакции за 2 часа
        tx_ev = await session.execute(text(f"""
            SELECT 'transaction' as type, t.created_at as ts, t.user_id,
                   u.first_name, u.username, t.type as subtype, t.category
            FROM transactions t LEFT JOIN users u ON u.telegram_id=t.user_id
            WHERE t.created_at >= {_NOW_TZ} - INTERVAL '2 hours' AND t.is_active=true
            ORDER BY t.created_at DESC LIMIT 15
        """))
        nu_ev = await session.execute(text(f"""
            SELECT 'new_user' as type, created_at as ts, telegram_id as user_id,
                   first_name, username,
                   CASE WHEN is_registered THEN 'registered' ELSE 'started' END as subtype
            FROM users WHERE created_at >= {_NOW_TZ} - INTERVAL '2 hours'
            ORDER BY created_at DESC LIMIT 10
        """))
        ai_ev = await session.execute(text(f"""
            SELECT 'ai_chat' as type, cm.created_at as ts, cm.user_id,
                   u.first_name, u.username, 'message' as subtype
            FROM chat_messages cm LEFT JOIN users u ON u.telegram_id=cm.user_id
            WHERE cm.created_at >= {_NOW_TZ} - INTERVAL '2 hours'
              AND cm.role='user' AND cm.is_active=true
            ORDER BY cm.created_at DESC LIMIT 10
        """))

    def iso(v): return v.isoformat() if v else None

    events = []
    for row in tx_ev:
        events.append({"type":"transaction","ts":iso(row.ts),"user_id":row.user_id,"name":row.first_name or f"User {row.user_id}","username":row.username,"subtype":row.subtype,"detail":row.category or ""})
    for row in nu_ev:
        events.append({"type":"new_user","ts":iso(row.ts),"user_id":row.user_id,"name":row.first_name or f"User {row.user_id}","username":row.username,"subtype":row.subtype,"detail":""})
    for row in ai_ev:
        events.append({"type":"ai_chat","ts":iso(row.ts),"user_id":row.user_id,"name":row.first_name or f"User {row.user_id}","username":row.username,"subtype":"message","detail":""})
    events.sort(key=lambda e: e["ts"] or "", reverse=True)

    return {
        "online_count": int(online_count or 0),
        "online_users": [
            {"telegram_id":row.telegram_id,"name":row.first_name or f"User {row.telegram_id}","username":row.username,"last_seen_at":iso(row.last_seen_at),"source":row.source,"is_registered":row.is_registered,"session_start":iso(row.session_start) if hasattr(row,'session_start') else None}
            for row in online_raw
        ],
        "events": events[:30],
        "server_time": now.isoformat(),
    }

# ── Overview, Users, Activity, Sessions, Stats, User detail ───────────────────

@router.get("/overview")
async def admin_overview(_: str = Depends(require_admin)):
    now = now_tashkent()
    d1 = now - timedelta(days=1); d7 = now - timedelta(days=7); d30 = now - timedelta(days=30)
    async with async_session_maker() as session:
        tu = (await session.execute(select(func.count()).select_from(User))).scalar()
        ru = (await session.execute(select(func.count()).select_from(User).where(User.is_registered==True))).scalar()
        bu = (await session.execute(select(func.count()).select_from(User).where(User.is_bot_blocked==True))).scalar()
        ad = (await session.execute(select(func.count()).select_from(User).where(User.last_seen_at>=d1))).scalar()
        aw = (await session.execute(select(func.count()).select_from(User).where(User.last_seen_at>=d7))).scalar()
        am = (await session.execute(select(func.count()).select_from(User).where(User.last_seen_at>=d30))).scalar()
        tt = (await session.execute(select(func.count()).select_from(Transaction).where(Transaction.is_active==True))).scalar()
        td = (await session.execute(select(func.count()).select_from(Transaction).where(Transaction.is_active==True,Transaction.date>=d1))).scalar()
        tw = (await session.execute(select(func.count()).select_from(Transaction).where(Transaction.is_active==True,Transaction.date>=d7))).scalar()
        xu = (await session.execute(select(func.count(distinct(Transaction.user_id))).where(Transaction.is_active==True))).scalar()
        ug=(await session.execute(select(func.count(distinct(Goal.user_id))).where(Goal.is_active==True))).scalar()
        ud=(await session.execute(select(func.count(distinct(Debt.user_id))).where(Debt.is_active==True))).scalar()
        uc=(await session.execute(select(func.count(distinct(Credit.user_id))).where(Credit.is_active==True))).scalar()
        udp=(await session.execute(select(func.count(distinct(Deposit.user_id))).where(Deposit.is_active==True))).scalar()
        ub=(await session.execute(select(func.count(distinct(Budget.user_id))).where(Budget.is_active==True))).scalar()
        up=(await session.execute(select(func.count(distinct(SavedPayment.user_id))).where(SavedPayment.is_active==True))).scalar()
        ua=(await session.execute(select(func.count(distinct(ChatMessage.user_id))).where(ChatMessage.is_active==True))).scalar()
        ta=(await session.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.is_active==True))).scalar()
        aw_ai=(await session.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.is_active==True,ChatMessage.created_at>=d7))).scalar()
    b=ru or 1
    return {"users":{"total":tu,"registered":ru,"unfinished":tu-ru,"blocked":bu,"active_day":ad,"active_week":aw,"active_month":am,"with_transactions":xu},"transactions":{"total":tt,"today":td,"week":tw},"modules":{"goals":{"users":ug,"pct":round(ug/b*100)},"debts":{"users":ud,"pct":round(ud/b*100)},"credits":{"users":uc,"pct":round(uc/b*100)},"deposits":{"users":udp,"pct":round(udp/b*100)},"budgets":{"users":ub,"pct":round(ub/b*100)},"payments":{"users":up,"pct":round(up/b*100)},"ai_chat":{"users":ua,"pct":round(ua/b*100)}},"ai":{"total_messages":ta,"messages_week":aw_ai}}


@router.get("/users")
async def admin_users(limit:int=20,offset:int=0,search:str="",_:str=Depends(require_admin)):
    async with async_session_maker() as session:
        q=select(User).order_by(User.last_seen_at.desc().nullslast())
        if search:
            q=q.where((User.first_name.ilike(f"%{search}%"))|(User.username.ilike(f"%{search}%"))|(User.telegram_id==(int(search) if search.isdigit() else -1)))
        total=(await session.execute(select(func.count()).select_from(q.subquery()))).scalar()
        users=(await session.execute(q.limit(limit).offset(offset))).scalars().all()
        result=[]
        for u in users:
            tc=(await session.execute(select(func.count()).select_from(Transaction).where(Transaction.user_id==u.telegram_id,Transaction.is_active==True))).scalar()
            mc=(await session.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.user_id==u.telegram_id,ChatMessage.is_active==True))).scalar()
            mods=[]
            for model,nm in [(Goal,"goals"),(Debt,"debts"),(Credit,"credits"),(Deposit,"deposits"),(Budget,"budgets"),(SavedPayment,"payments")]:
                if (await session.execute(select(func.count()).select_from(model).where(model.user_id==u.telegram_id,model.is_active==True))).scalar()>0: mods.append(nm)
            # Онлайн через активную сессию (если сессии есть) или через last_seen_at (если сессий нет)
            has_any_session = (await session.execute(text(f"SELECT 1 FROM user_sessions WHERE user_id={u.telegram_id} LIMIT 1"))).scalar()
            if has_any_session:
                # Мини-апп пользователь — онлайн только через активную незакрытую сессию
                active_sess = (await session.execute(text(f"""
                    SELECT 1 FROM user_sessions
                    WHERE user_id={u.telegram_id} AND ended_at IS NULL
                      AND last_ping_at >= {_NOW_TZ} - INTERVAL '{_SESSION_PING_SEC} seconds'
                    LIMIT 1
                """))).scalar()
                is_online = bool(active_sess)
            else:
                # Бот-пользователь — онлайн через last_seen_at
                online_cutoff = now_tashkent() - timedelta(minutes=_ONLINE_MIN)
                is_online = bool(u.last_seen_at and u.last_seen_at >= online_cutoff)
            result.append({"telegram_id":u.telegram_id,"first_name":u.first_name,"last_name":u.last_name,"username":u.username,"lang":u.lang,"is_registered":u.is_registered,"is_bot_blocked":u.is_bot_blocked,"last_seen_at":u.last_seen_at.isoformat() if u.last_seen_at else None,"created_at":u.created_at.isoformat() if u.created_at else None,"tx_count":tc,"ai_msg_count":mc,"modules":mods,"is_online":is_online})
        return {"total":total,"users":result}


@router.get("/activity")
async def admin_activity(_:str=Depends(require_admin)):
    # Для дат используем UTC (транзакции хранятся в UTC)
    async with async_session_maker() as session:
        nu=await session.execute(text(f"SELECT DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Tashkent') as day,COUNT(*) as cnt FROM users WHERE created_at>={_NOW_TZ}-INTERVAL '30 days' GROUP BY day ORDER BY day"))
        tx=await session.execute(text("SELECT DATE(date) as day,COUNT(*) as cnt FROM transactions WHERE is_active=true AND date>=NOW()-INTERVAL '30 days' GROUP BY day ORDER BY day"))
        ai=await session.execute(text(f"SELECT DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Tashkent') as day,COUNT(*) as cnt FROM chat_messages WHERE is_active=true AND created_at>={_NOW_TZ}-INTERVAL '30 days' GROUP BY day ORDER BY day"))
    def d(rows): return {str(r.day):r.cnt for r in rows}
    return {"new_users":d(nu),"transactions":d(tx),"ai_messages":d(ai)}


@router.get("/sessions")
async def admin_sessions(period:int=30,_:str=Depends(require_admin)):
    """
    Аналитика сессий.
    duration_sec может быть NULL для незакрытых сессий —
    считаем их через last_ping_at - started_at.
    """
    def r(v): return int(v) if v else 0
    # Для открытых сессий берём длительность до последнего пинга
    dur_expr = "COALESCE(duration_sec, GREATEST(0, EXTRACT(EPOCH FROM (last_ping_at - started_at))::INT))"
    # Минимальный порог — 1 секунда (исключаем мусорные записи)
    min_dur = 1
    async with async_session_maker() as session:
        a=(await session.execute(text(f"""
            SELECT
                ROUND(AVG({dur_expr})) as avg_sec,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY {dur_expr})) as median_sec,
                MAX({dur_expr}) as max_sec,
                COUNT(*) as total_sessions,
                COUNT(DISTINCT user_id) as unique_users,
                ROUND(SUM({dur_expr})/60.0) as total_min
            FROM user_sessions
            WHERE started_at >= NOW() - INTERVAL '{period} days'
              AND {dur_expr} >= {min_dur}
        """))).fetchone()
        h=(await session.execute(text(f"""
            SELECT
                EXTRACT(HOUR FROM started_at) as hour,
                COUNT(*) as cnt,
                ROUND(AVG({dur_expr})) as avg_sec
            FROM user_sessions
            WHERE started_at >= NOW() - INTERVAL '{period} days'
            GROUP BY hour ORDER BY hour
        """))).fetchall()
        t=(await session.execute(text(f"""
            SELECT u.user_id, us.first_name, us.last_name, us.username,
                   COUNT(*) as sessions,
                   ROUND(SUM({dur_expr})/60.0) as total_min,
                   ROUND(AVG({dur_expr})) as avg_sec
            FROM user_sessions u LEFT JOIN users us ON us.telegram_id=u.user_id
            WHERE u.started_at >= NOW() - INTERVAL '{period} days'
              AND {dur_expr} >= {min_dur}
            GROUP BY u.user_id,us.first_name,us.last_name,us.username
            ORDER BY total_min DESC LIMIT 10
        """))).fetchall()
        dl=(await session.execute(text(f"""
            SELECT DATE(started_at) as day,
                   COUNT(*) as sessions,
                   COUNT(DISTINCT user_id) as users,
                   ROUND(AVG({dur_expr})) as avg_sec
            FROM user_sessions
            WHERE started_at >= NOW() - INTERVAL '{period} days'
            GROUP BY day ORDER BY day
        """))).fetchall()
    return {
        "summary": {
            "avg_sec":       r(a.avg_sec) if a else 0,
            "median_sec":    r(a.median_sec) if a else 0,
            "max_sec":       r(a.max_sec) if a else 0,
            "total_sessions":r(a.total_sessions) if a else 0,
            "unique_users":  r(a.unique_users) if a else 0,
            "total_min":     r(a.total_min) if a else 0,
        },
        "hourly":    [{"hour":int(row.hour),"count":int(row.cnt),"avg_sec":r(row.avg_sec)} for row in h],
        "top_users": [{"user_id":row.user_id,"name":" ".join(filter(None,[row.first_name,row.last_name]))or"—","username":row.username,"sessions":int(row.sessions),"total_min":r(row.total_min),"avg_sec":r(row.avg_sec)} for row in t],
        "daily":     [{"day":str(row.day),"sessions":int(row.sessions),"users":int(row.users),"avg_sec":r(row.avg_sec)} for row in dl],
    }


@router.get("/stats")
async def admin_stats(period:int=30,_:str=Depends(require_admin)):
    def r(v): return int(v) if v else 0
    def pct(c,p): return round((c-p)/p*100,1) if p else None
    now=now_tashkent(); prev=now-timedelta(days=period*2); curr=now-timedelta(days=period)
    async with async_session_maker() as session:
        nc=(await session.execute(select(func.count()).select_from(User).where(User.created_at>=curr))).scalar()
        np=(await session.execute(select(func.count()).select_from(User).where(User.created_at>=prev,User.created_at<curr))).scalar()
        tc=(await session.execute(select(func.count()).select_from(Transaction).where(Transaction.is_active==True,Transaction.date>=curr))).scalar()
        tp=(await session.execute(select(func.count()).select_from(Transaction).where(Transaction.is_active==True,Transaction.date>=prev,Transaction.date<curr))).scalar()
        ac=(await session.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.is_active==True,ChatMessage.created_at>=curr))).scalar()
        sr=(await session.execute(text(f"SELECT COUNT(*) as cnt,ROUND(AVG(duration_sec)) as avg_sec FROM user_sessions WHERE started_at>=NOW()-INTERVAL '{period} days' AND duration_sec>5"))).fetchone()
    return {"new_users":{"value":r(nc),"change":pct(nc,np)},"transactions":{"value":r(tc),"change":pct(tc,tp)},"ai_messages":{"value":r(ac),"change":None},"avg_session":{"value":r(sr.avg_sec) if sr else 0,"change":None},"total_sessions":{"value":r(sr.cnt) if sr else 0,"change":None}}


@router.get("/users/{uid}/sessions")
async def admin_user_sessions(uid: int, _: str = Depends(require_admin)):
    """История сессий конкретного пользователя."""
    async with async_session_maker() as session:
        rows = (await session.execute(text(f"""
            SELECT
                id,
                started_at,
                last_ping_at,
                ended_at,
                duration_sec,
                GREATEST(1, COALESCE(
                    duration_sec,
                    EXTRACT(EPOCH FROM (
                        COALESCE(ended_at, last_ping_at) - started_at
                    ))::INT
                )) as dur_sec,
                entry_page,
                CASE WHEN ended_at IS NULL THEN true ELSE false END as is_active
            FROM user_sessions
            WHERE user_id = {uid}
            ORDER BY started_at DESC
            LIMIT 100
        """))).fetchall()

    def iso(v): return v.isoformat() if v else None

    return {
        "sessions": [
            {
                "id":         row.id,
                "started_at": iso(row.started_at),
                "ended_at":   iso(row.ended_at),
                "dur_sec":    int(row.dur_sec or 1),
                "entry_page": row.entry_page,
                "is_active":  row.is_active,
            }
            for row in rows
        ],
        "total": len(rows),
    }


@router.get("/users/{uid}")
async def admin_user_detail(uid:int,_:str=Depends(require_admin)):
    def r(v): return int(v) if v else 0
    online_cutoff=now_tashkent()-timedelta(minutes=_ONLINE_MIN)
    async with async_session_maker() as session:
        user=(await session.execute(select(User).where(User.telegram_id==uid))).scalar_one_or_none()
        if not user: raise HTTPException(status_code=404,detail="User not found")
        tc=(await session.execute(select(func.count()).select_from(Transaction).where(Transaction.user_id==uid,Transaction.is_active==True))).scalar()
        tt=(await session.execute(text(f"SELECT type,COUNT(*) as cnt FROM transactions WHERE user_id={uid} AND is_active=true GROUP BY type"))).fetchall()
        sr=(await session.execute(text(f"SELECT COUNT(*) as cnt,ROUND(AVG(duration_sec)) as avg_sec,ROUND(SUM(duration_sec)/60.0) as total_min FROM user_sessions WHERE user_id={uid} AND duration_sec>5"))).fetchone()
        ai=(await session.execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.user_id==uid,ChatMessage.is_active==True))).scalar()
        ar=(await session.execute(text(f"SELECT DATE(date) as day,COUNT(*) as cnt FROM transactions WHERE user_id={uid} AND is_active=true AND date>=NOW()-INTERVAL '30 days' GROUP BY day ORDER BY day"))).fetchall()
    is_online=bool(user.last_seen_at and user.last_seen_at>=online_cutoff)
    return {"user":{"telegram_id":user.telegram_id,"first_name":user.first_name,"last_name":user.last_name,"username":user.username,"lang":user.lang,"is_registered":user.is_registered,"is_bot_blocked":user.is_bot_blocked,"created_at":user.created_at.isoformat() if user.created_at else None,"last_seen_at":user.last_seen_at.isoformat() if user.last_seen_at else None,"is_online":is_online},"transactions":{"total":tc,"by_type":{row.type:int(row.cnt) for row in tt}},"sessions":{"count":r(sr.cnt) if sr else 0,"avg_sec":r(sr.avg_sec) if sr else 0,"total_min":r(sr.total_min) if sr else 0},"ai_messages":ai,"activity_30d":{str(row.day):int(row.cnt) for row in ar}}
