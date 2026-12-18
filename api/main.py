import logging
import math
import os
import time
from contextlib import asynccontextmanager
from collections import defaultdict

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api.routers import (
    dashboard, transactions, debts, credits, webhook,
    reports, ai_chat, goals, deposits, saved_payments, budgets, users, admin, session,
    leaderboard, currency, broadcast,
)
from api.routers import admin_stream
from api.deps import _verify_telegram_data, client_ip
from config.settings import settings
from core.security import ids as IDS
from db.base import engine
from db.models import (  # noqa: F401
    Transaction, Debt, Credit, User, Report, Goal,
    Deposit, SavedPayment, Budget, ChatMessage, BotMessage,
    Broadcast, BroadcastLog,
)

logger = logging.getLogger(__name__)


# Команды, которые старт API выполняет после create_all: так v0.9.0 менял схему без миграций.
# По ним же тесты строят базу формы v0.9.0 (tests/conftest.py).
START_SQL = (
    "ALTER TABLE transactions   ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE transactions   ADD COLUMN IF NOT EXISTS person_name VARCHAR(200)",
    "ALTER TABLE debts          ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE goals          ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE deposits       ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE saved_payments ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE budgets        ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE chat_messages  ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE bot_messages   ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS lang VARCHAR(5) NOT NULL DEFAULT 'ru'",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS pulse_enabled BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS daily_report_enabled BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS onboarding_done BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS features_version INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS is_registered BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS is_bot_blocked BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE users          ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP",
    # Все пользователи у кого есть телефон — уже зарегистрированы
    "UPDATE users SET is_registered = TRUE WHERE phone IS NOT NULL AND phone != ''",
    # Таблица сессий мини-аппа
    """CREATE TABLE IF NOT EXISTS user_sessions (
        id SERIAL PRIMARY KEY,
        user_id BIGINT NOT NULL,
        started_at TIMESTAMP NOT NULL DEFAULT NOW(),
        last_ping_at TIMESTAMP NOT NULL DEFAULT NOW(),
        ended_at TIMESTAMP,
        duration_sec INTEGER,
        entry_page VARCHAR(50)
    )""",
    # Таблицы рассылок
    """CREATE TABLE IF NOT EXISTS broadcasts (
        id SERIAL PRIMARY KEY,
        title VARCHAR(200) NOT NULL,
        text TEXT NOT NULL,
        photo_url VARCHAR(500),
        target VARCHAR(20) NOT NULL DEFAULT 'all',
        status VARCHAR(20) NOT NULL DEFAULT 'draft',
        created_at TIMESTAMP,
        started_at TIMESTAMP,
        finished_at TIMESTAMP,
        created_by VARCHAR(100),
        total INTEGER NOT NULL DEFAULT 0,
        sent INTEGER NOT NULL DEFAULT 0,
        failed INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS broadcast_logs (
        id SERIAL PRIMARY KEY,
        broadcast_id INTEGER REFERENCES broadcasts(id),
        user_id BIGINT NOT NULL,
        status VARCHAR(20) NOT NULL,
        error VARCHAR(300),
        sent_at TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS ix_broadcast_logs_broadcast_id ON broadcast_logs(broadcast_id)",
    "CREATE INDEX IF NOT EXISTS ix_broadcast_logs_user_id ON broadcast_logs(user_id)",
    # Меняем photo_url с VARCHAR(500) на TEXT если ещё не изменено
    "ALTER TABLE broadcasts ALTER COLUMN photo_url TYPE TEXT",
    # UZ контент
    "ALTER TABLE broadcasts ADD COLUMN IF NOT EXISTS text_uz TEXT",
    "ALTER TABLE broadcasts ADD COLUMN IF NOT EXISTS photo_url_uz TEXT",
    # Узбекский контент и кнопка (новые поля)
    "ALTER TABLE broadcasts ADD COLUMN IF NOT EXISTS text_uz TEXT",
    "ALTER TABLE broadcasts ADD COLUMN IF NOT EXISTS photo_url_uz TEXT",
    "ALTER TABLE broadcasts ADD COLUMN IF NOT EXISTS add_open_button BOOLEAN NOT NULL DEFAULT TRUE",
    # Таблица кэша курсов валют — данные хранятся бессрочно
    """CREATE TABLE IF NOT EXISTS currency_cache (
        key      VARCHAR(50) PRIMARY KEY,
        value    TEXT        NOT NULL,
        saved_at DOUBLE PRECISION NOT NULL DEFAULT 0
    )""",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        from db.base import Base
        await conn.run_sync(Base.metadata.create_all)
        from sqlalchemy import text
        for sql in START_SQL:
            await conn.execute(text(sql))
    yield
    await engine.dispose()


app = FastAPI(title="Finance AI Bot API", lifespan=lifespan)

# ── Honeypot paths ────────────────────────────────────────────────────────────
_HONEYPOT_PATHS = {
    "/api/admin", "/wp-admin", "/phpMyAdmin", "/phpmyadmin",
    "/.env", "/.git", "/config", "/backup", "/db", "/database",
    "/api/users/list", "/api/debug", "/api/internal",
    "/console", "/shell", "/api/v1/admin",
}
_SCAN_PATTERNS = (".php", ".asp", ".aspx", ".jsp", "wp-login", "xmlrpc", "cgi-bin")

# ── Rate limiting (простой in-memory) ────────────────────────────────────────
_rate_store: dict[str, list[float]] = defaultdict(list)
_RATE_LIMITS: dict[str, tuple[int, int]] = {
    "/api/ai/chat": (10, 60),
    "/api/reports": (5, 60),
    "default":      (120, 60),  # 120 req / 60 сек — достаточно для mini app
}
_RATE_WINDOW_SEC = max(window for _, window in _RATE_LIMITS.values())
_next_rate_sweep = 0.0


def _get_limit(path: str) -> tuple[int, int]:
    for prefix, lim in _RATE_LIMITS.items():
        if prefix != "default" and path.startswith(prefix):
            return lim
    return _RATE_LIMITS["default"]


def _is_rate_limited(ip: str, path: str) -> bool:
    global _next_rate_sweep
    # Webhook никогда не лимитируем — Telegram шлёт пачками
    if path.startswith("/webhook"):
        return False
    limit, window = _get_limit(path)
    now = time.time()
    if now >= _next_rate_sweep:  # раз в окно удаляем записи старше окна
        _next_rate_sweep = now + _RATE_WINDOW_SEC
        IDS.forget_stale(_rate_store, now, _RATE_WINDOW_SEC)
    key = f"{ip}:{path[:30]}"
    hits = [t for t in _rate_store.pop(key, ()) if now - t < window]
    limited = len(hits) >= limit
    if not limited:
        hits.append(now)
    _rate_store[key] = hits  # в конец словаря: давние адреса — в начале
    IDS.forget_oldest(_rate_store)
    return limited


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    path = request.url.path
    ip   = client_ip(request)

    # 1. IDS блокировка
    blocked, reason = IDS.is_blocked(ip)
    if blocked:
        logger.warning("IDS: blocked %s (%s)", ip, reason)
        return JSONResponse(status_code=403, content={"detail": "Access denied"})

    # 2. Honeypot: в журнал — сработавшая ловушка, а не адрес запроса (в нём бывает текст пользователя)
    trap = path if path in _HONEYPOT_PATHS else next((p for p in _SCAN_PATTERNS if p in path), None)
    if trap:
        IDS.record_honeypot_hit(ip, trap)
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    # 3. Admin IP whitelist — проверяем ДО rate limit
    #    Любой запрос к /admin* или /api/admin* → проверка IP
    is_admin_path = path.startswith("/api/admin") or path.startswith("/admin")
    if is_admin_path and settings.admin_allowed_ips:
        allowed = [x.strip() for x in settings.admin_allowed_ips.split(",") if x.strip()]
        if allowed and ip not in allowed:
            # Возвращаем 404, а не 403 — чтобы не раскрывать что панель существует
            logger.warning("Admin IP blocked: %s → %s", ip, path)
            IDS.record_auth_failure(ip)
            return JSONResponse(status_code=404, content={"detail": "Not found"})

    # 4. Rate limit
    if _is_rate_limited(ip, path):
        return JSONResponse(status_code=429, content={"detail": "Too many requests"})

    # 5. Обработка запроса
    try:
        response: Response = await call_next(request)
    except Exception as exc:
        route = getattr(request.scope.get("route"), "path", "?")  # шаблон маршрута: в адресе бывают имена
        logger.error("Unhandled exception in %s %s: %s", request.method, route, exc, exc_info=True)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    # 6. Детектор 404-сканирования: считаем только неизвестные адреса от запросов без подписи
    #    Telegram. 404 существующего маршрута (запись не найдена) и запросы Mini App с подписью,
    #    даже устаревшей (в том числе имя с «/», которое не совпадает ни с одним маршрутом), — обычная работа.
    if (
        response.status_code == 404
        and path.startswith("/api/")
        and request.scope.get("route") is None
        and _verify_telegram_data(request.headers.get("X-Telegram-Init-Data", ""), max_age_sec=None) is None
    ):
        IDS.record_scan_hit(ip)

    # 7. Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Server"] = "webserver"
    return response

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    # Без введённых значений (input) и без пути запроса: в них бывает текст пользователя
    route = getattr(request.scope.get("route"), "path", "?")
    errors = [(e.get("loc"), e.get("type")) for e in exc.errors()]
    logging.error("422 on %s %s — %s", request.method, route, errors)
    # jsonable_encoder: в ctx бывают ValueError своих проверок и Decimal пределов — без него ответ падает в 500;
    # NaN и бесконечность из тела JSON не пишет — во введённом значении они строкой
    detail = jsonable_encoder(exc.errors(), custom_encoder={float: lambda v: v if math.isfinite(v) else str(v)})
    return JSONResponse(status_code=422, content={"detail": detail})


_allowed_origins = (
    ["*"] if settings.debug
    else [settings.mini_app_url] if settings.mini_app_url
    else ["*"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Telegram-Init-Data"],
)

app.include_router(webhook.router,        prefix="/webhook",            tags=["webhook"])
app.include_router(transactions.router,   prefix="/api/transactions",   tags=["transactions"])
app.include_router(debts.router,          prefix="/api/debts",          tags=["debts"])
app.include_router(credits.router,        prefix="/api/credits",        tags=["credits"])
app.include_router(dashboard.router,      prefix="/api/dashboard",      tags=["dashboard"])
app.include_router(reports.router,        prefix="/api/reports",        tags=["reports"])
app.include_router(ai_chat.router,        prefix="/api/ai",             tags=["ai"])
app.include_router(goals.router,          prefix="/api/goals",          tags=["goals"])
app.include_router(deposits.router,       prefix="/api/deposits",       tags=["deposits"])
app.include_router(saved_payments.router, prefix="/api/saved-payments", tags=["saved-payments"])
app.include_router(budgets.router,        prefix="/api/budgets",        tags=["budgets"])
app.include_router(users.router,          prefix="/api/users",          tags=["users"])
app.include_router(admin.router,          prefix="/api/admin",          tags=["admin"])
app.include_router(admin_stream.router,   prefix="/api/admin",          tags=["admin-stream"])
app.include_router(session.router,        prefix="/api/session",        tags=["session"])
app.include_router(leaderboard.router,    prefix="/api/leaderboard",    tags=["leaderboard"])
app.include_router(currency.router,       prefix="/api/currency",        tags=["currency"])
app.include_router(broadcast.router,      prefix="/api/broadcast",       tags=["broadcast"])


# Версия выпуска — из файла VERSION, прочитанного при старте: /health показывает, какой код работает
with open(os.path.join(os.path.dirname(__file__), "..", "VERSION"), encoding="utf-8") as _version_file:
    VERSION = _version_file.read().strip()


@app.get("/health")
async def health():
    return {"status": "ok", "version": VERSION}


# ── Admin panel — ОБЯЗАТЕЛЬНО до app.mount("/") ───────────────────────────────
# StaticFiles mount на "/" перехватывает ВСЕ пути, поэтому admin роут
# должен быть зарегистрирован ДО mount, иначе получаем 404.
_admin_dir = os.path.join(os.path.dirname(__file__), "..", "admin")
if os.path.isdir(_admin_dir) and settings.admin_slug:
    _admin_url = f"/admin-{settings.admin_slug}"

    @app.get(_admin_url, include_in_schema=False)
    @app.get(_admin_url + "/", include_in_schema=False)
    async def admin_panel(request: Request):
        if settings.admin_allowed_ips:
            ip = client_ip(request)
            allowed = [x.strip() for x in settings.admin_allowed_ips.split(",") if x.strip()]
            if allowed and ip not in allowed:
                return JSONResponse(status_code=404, content={"detail": "Not found"})
        from fastapi.responses import FileResponse as _FR
        resp = _FR(os.path.join(_admin_dir, "index.html"))
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        return resp

    logger.info("Admin panel available at: %s", _admin_url)


# ── Mini app SPA — после всех явных роутов ───────────────────────────────────
_dist = os.path.join(os.path.dirname(__file__), "..", "mini_app", "dist")
if os.path.isdir(_dist):
    from fastapi.responses import FileResponse

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    async def spa_index():
        resp = FileResponse(os.path.join(_dist, "index.html"))
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        return resp

    app.mount("/", StaticFiles(directory=_dist), name="static")
