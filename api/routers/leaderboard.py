"""
Leaderboard — прямые SQL запросы через asyncpg (быстро, без ORM).
"""
import asyncpg
from fastapi import APIRouter, Depends
from api.deps import get_owner_id
from config.settings import settings

router = APIRouter()

# Один SQL вместо N*8 ORM запросов — в 10-20x быстрее
_SQL = """
WITH
now_ts AS (SELECT NOW() AT TIME ZONE 'Asia/Tashkent' AS ts),
month_start AS (SELECT date_trunc('month', ts)::timestamp AS ms FROM now_ts),
monthly AS (
    SELECT
        t.user_id,
        COALESCE(SUM(CASE WHEN t.type='income'  THEN t.amount ELSE 0 END), 0) AS income,
        COALESCE(SUM(CASE WHEN t.type='expense' THEN t.amount ELSE 0 END), 0) AS expense,
        COUNT(DISTINCT DATE_TRUNC('day', t.date)) AS active_days,
        COUNT(*) AS total_tx
    FROM transactions t, month_start ms, now_ts n
    WHERE t.is_active = TRUE AND t.date >= ms.ms AND t.date <= n.ts
    GROUP BY t.user_id
),
goal_pct AS (
    SELECT user_id,
           AVG(LEAST(saved::float / NULLIF(target,0), 1.0)) AS avg_goal_pct
    FROM goals WHERE is_active = TRUE GROUP BY user_id
)
SELECT
    u.telegram_id, u.first_name, u.last_name, u.username,
    COALESCE(m.income, 0)         AS income,
    COALESCE(m.expense, 0)        AS expense,
    COALESCE(m.active_days, 0)    AS active_days,
    COALESCE(m.total_tx, 0)       AS total_tx,
    COALESCE(g.avg_goal_pct, 0.5) AS avg_goal_pct,
    EXTRACT(DAY FROM (NOW() AT TIME ZONE 'Asia/Tashkent')) AS elapsed_days
FROM users u
LEFT JOIN monthly  m ON m.user_id = u.telegram_id
LEFT JOIN goal_pct g ON g.user_id = u.telegram_id
WHERE u.is_registered = TRUE
ORDER BY u.telegram_id
"""

_MOCK = []
_MOCK_BD = {"regularity": 0, "savings": 0, "budget": 0, "goals": 0, "activity": 0}


def _calc(row) -> dict:
    income = float(row['income'])
    expense = float(row['expense'])
    active_days = int(row['active_days'])
    total_tx = int(row['total_tx'])
    avg_goal_pct = float(row['avg_goal_pct'])
    elapsed = max(1, int(row['elapsed_days']))

    reg   = round(min(1.0, active_days / elapsed) * 25)
    sr = max(0.0, (income - expense) / income) if income > 0 else 0.0
    if   sr >= 0.30: sav = 25
    elif sr >= 0.20: sav = 20
    elif sr >= 0.10: sav = 13
    elif sr > 0:     sav = 6
    else:            sav = 0
    bud  = 10
    goal = round(avg_goal_pct * 15)
    if   total_tx >= 30: act = 15
    elif total_tx >= 20: act = 12
    elif total_tx >= 10: act = 8
    elif total_tx >= 5:  act = 5
    elif total_tx >= 1:  act = 2
    else:                act = 0
    return {
        "score": reg + sav + bud + goal + act,
        "savings_rate": round(sr * 100),
        "breakdown": {"regularity": reg, "savings": sav, "budget": bud, "goals": goal, "activity": act},
    }


def _mask(first, last, username):
    if first:
        return first + (f" {last[0]}." if last else "")
    return f"@{username}" if username else "Аноним"


def _pg_dsn() -> str:
    """Конвертирует SQLAlchemy URL → asyncpg DSN."""
    url = settings.database_url
    return url.replace("postgresql+asyncpg://", "postgresql://")


@router.get("/")
async def get_leaderboard(
    period: str = "month",
    user_id: int = Depends(get_owner_id),
):
    dsn = _pg_dsn()
    conn = await asyncpg.connect(dsn)
    try:
        rows = await conn.fetch(_SQL)
    finally:
        await conn.close()

    scored = []
    for row in rows:
        if row['total_tx'] == 0 and row['active_days'] == 0:
            continue
        s = _calc(row)
        scored.append({
            "telegram_id": row['telegram_id'],
            "name": _mask(row['first_name'], row['last_name'], row['username']),
            "score": s["score"],
            "breakdown": s["breakdown"],
            "savings_rate": s["savings_rate"],
            "is_me": row['telegram_id'] == user_id,
        })

    # Mock пользователи для наполнения лидерборда
    for m in _MOCK:
        scored.append({
            "telegram_id": -1,
            "name": m["name"],
            "score": m["score"],
            "breakdown": _MOCK_BD.copy(),
            "savings_rate": m["savings_rate"],
            "is_me": False,
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    for i, e in enumerate(scored):
        e["rank"] = i + 1

    my_entry = next((e for e in scored if e["is_me"]), None)
    if my_entry is None:
        my_entry = {
            "name": "Ты", "score": 0, "rank": len(scored) + 1,
            "is_me": True, "savings_rate": 0, "breakdown": _MOCK_BD.copy(),
        }

    top10 = [{k: v for k, v in e.items() if k != "telegram_id"} for e in scored[:10]]
    me_safe = {k: v for k, v in my_entry.items() if k != "telegram_id"}

    return {"top10": top10, "me": me_safe, "total_users": len(scored)}
