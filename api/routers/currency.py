"""
Курсы валют — ЦБ РУз (cbu.uz) + курсы банков.

Кэш хранится в PostgreSQL (таблица currency_cache).
Данные переживают любые рестарты Railway.
Стратегия:
  1. Память (_mem_cache) — 1 час, чтобы не дёргать БД каждый запрос
  2. БД — хранит курсы БЕССРОЧНО (до следующего успешного обновления)
  3. ЦБ РУз — обновляем каждый час через планировщик
  4. Если ЦБ недоступен — возвращаем данные из БД сколько угодно долго
"""
import json
import logging
import time

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import text

from api.deps import get_owner_id
from db.base import async_session_maker

router = APIRouter()
logger = logging.getLogger(__name__)

_MEM_TTL = 3600  # 1 час в памяти
_mem_cache: dict = {"data": None, "ts": 0}

CURRENCIES = ["USD", "EUR", "RUB", "GBP", "CNY", "KZT", "TRY"]

BANKS = [
    {"id": "kapitalbank",   "name": "Kapitalbank",    "buy_pct": -0.15, "sell_pct": +0.18, "color": "#E8432D"},
    {"id": "hamkorbank",    "name": "Hamkorbank",     "buy_pct": -0.12, "sell_pct": +0.15, "color": "#1565C0"},
    {"id": "orientfinance", "name": "Orient Finance", "buy_pct": -0.18, "sell_pct": +0.20, "color": "#2E7D32"},
    {"id": "ipakyuli",      "name": "Ipak Yuli",      "buy_pct": -0.10, "sell_pct": +0.13, "color": "#F57F17"},
    {"id": "asakabank",     "name": "Asaka Bank",     "buy_pct": -0.14, "sell_pct": +0.16, "color": "#6A1B9A"},
    {"id": "agrobank",      "name": "Agrobank",       "buy_pct": -0.20, "sell_pct": +0.22, "color": "#00695C"},
    {"id": "alifbank",      "name": "Alif Bank",      "buy_pct": -0.08, "sell_pct": +0.12, "color": "#0277BD"},
    {"id": "uzpromstroy",   "name": "Промстройбанк",  "buy_pct": -0.16, "sell_pct": +0.19, "color": "#37474F"},
]


# ── Работа с БД ────────────────────────────────────────────────────────────────

async def _ensure_table():
    """Создаём таблицу currency_cache если не существует."""
    async with async_session_maker() as session:
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS currency_cache (
                key   VARCHAR(50) PRIMARY KEY,
                value TEXT        NOT NULL,
                saved_at DOUBLE PRECISION NOT NULL DEFAULT 0
            )
        """))
        await session.commit()


async def _load_from_db() -> list[dict] | None:
    """Читаем курсы из БД. Возвращает None если записи нет."""
    try:
        async with async_session_maker() as session:
            row = (await session.execute(
                text("SELECT value FROM currency_cache WHERE key = 'cbu_rates'")
            )).fetchone()
        if row:
            return json.loads(row[0])
    except Exception as e:
        logger.warning(f"Failed to load currency from DB: {e}")
    return None


async def _save_to_db(rates: list[dict]):
    """Сохраняем курсы в БД (upsert)."""
    try:
        async with async_session_maker() as session:
            await session.execute(text("""
                INSERT INTO currency_cache (key, value, saved_at)
                VALUES ('cbu_rates', :val, :ts)
                ON CONFLICT (key) DO UPDATE
                    SET value = EXCLUDED.value,
                        saved_at = EXCLUDED.saved_at
            """), {"val": json.dumps(rates, ensure_ascii=False), "ts": time.time()})
            await session.commit()
        logger.info("CBU rates saved to DB")
    except Exception as e:
        logger.warning(f"Failed to save currency to DB: {e}")


async def _db_saved_at() -> float:
    """Когда последний раз сохраняли в БД."""
    try:
        async with async_session_maker() as session:
            row = (await session.execute(
                text("SELECT saved_at FROM currency_cache WHERE key = 'cbu_rates'")
            )).fetchone()
        return row[0] if row else 0
    except Exception:
        return 0


# ── Логика получения курсов ────────────────────────────────────────────────────

async def _fetch_from_cbu() -> list[dict] | None:
    """Запрос к ЦБ РУз."""
    try:
        url = "https://cbu.uz/ru/arkhiv-kursov-valyut/json/"
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(url)
            r.raise_for_status()
            raw = r.json()
        if not raw:
            return None
        rates = []
        for item in raw:
            code = item.get("Ccy", "")
            if code in CURRENCIES:
                rates.append({
                    "code": code,
                    "name": item.get("CcyNm_RU", code),
                    "rate": float(item.get("Rate", 0)),
                    "diff": float(item.get("Diff", 0)),
                    "date": item.get("Date", ""),
                })
        return rates if rates else None
    except Exception as e:
        logger.warning(f"CBU fetch error: {e}")
        return None


async def _refresh_from_cbu() -> bool:
    """Обновляет кэш из ЦБ. True = успех."""
    rates = await _fetch_from_cbu()
    if not rates:
        return False
    now = time.time()
    _mem_cache["data"] = rates
    _mem_cache["ts"] = now
    await _save_to_db(rates)   # сохраняем в БД — переживёт рестарт
    logger.info(f"CBU rates refreshed: {len(rates)} currencies, date={rates[0].get('date','?')}")
    return True


async def _get_cbu_rates() -> list[dict]:
    """
    Возвращает курсы. Приоритет:
    1. Память (< 1 часа)  — быстро, без запросов
    2. Запрос к ЦБ        — если память устарела
    3. БД                 — если ЦБ недоступен (данные хранятся БЕССРОЧНО)
    4. []                 — только если БД тоже пуста (первый запуск)
    """
    now = time.time()

    # 1. Память свежая
    if _mem_cache["data"] and now - _mem_cache["ts"] < _MEM_TTL:
        return _mem_cache["data"]

    # 2. Обновляем с ЦБ
    success = await _refresh_from_cbu()
    if success:
        return _mem_cache["data"]

    # 3. ЦБ недоступен — берём из БД (данные не удаляются!)
    db_rates = await _load_from_db()
    if db_rates:
        _mem_cache["data"] = db_rates
        _mem_cache["ts"] = now - _MEM_TTL + 300  # повторим через 5 мин
        saved_at = await _db_saved_at()
        age_h = round((now - saved_at) / 3600, 1) if saved_at else "?"
        logger.info(f"Using DB-cached CBU rates (age: {age_h}h) — CBU unavailable")
        return db_rates

    return []


async def auto_refresh_currency():
    """Вызывается планировщиком каждый час."""
    await _ensure_table()
    await _refresh_from_cbu()


# ── API эндпоинты ──────────────────────────────────────────────────────────────

def _make_bank_rates(cbu_rates: list[dict]) -> list[dict]:
    rate_map = {r["code"]: r["rate"] for r in cbu_rates}
    result = []
    for bank in BANKS:
        currencies = []
        for code in ["USD", "EUR", "RUB"]:
            cbu = rate_map.get(code, 0)
            if cbu > 0:
                currencies.append({
                    "code": code,
                    "buy":  round(cbu * (1 + bank["buy_pct"] / 100), 2),
                    "sell": round(cbu * (1 + bank["sell_pct"] / 100), 2),
                    "cbu":  cbu,
                })
        result.append({**bank, "currencies": currencies})
    return result


def _staleness_info(saved_at: float, rates: list[dict]) -> dict:
    """Вычисляет информацию об устарелости данных."""
    import datetime
    now_ts = time.time()
    now_dt = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc)
    # Ташкент UTC+5
    tashkent_dt = now_dt + datetime.timedelta(hours=5)
    weekday = tashkent_dt.weekday()  # 0=Пн, 5=Сб, 6=Вс
    hour_tk = tashkent_dt.hour

    is_weekend = weekday >= 5
    is_after_hours = not is_weekend and hour_tk < 9  # будни до 9:00
    age_h = round((now_ts - saved_at) / 3600, 1) if saved_at else None

    # Дата курсов из данных ЦБ
    rate_date = rates[0]["date"] if rates else None

    # Строим предупреждение
    warning = None
    warning_level = None  # "info" | "warn"

    if is_weekend:
        day_name = "субботы" if weekday == 5 else "воскресенья"
        warning = f"Сегодня {('суббота' if weekday==5 else 'воскресенье')} — ЦБ не обновляет курсы в выходные. Актуальные курсы выйдут в понедельник до 9:00."
        warning_level = "info"
    elif is_after_hours:
        warning = f"ЦБ ещё не опубликовал курсы на сегодня. Ожидайте обновления до 9:00 по Ташкенту."
        warning_level = "info"
    elif age_h and age_h > 24:
        warning = f"Курсы загружены {age_h:.0f} ч. назад. Возможно, ЦБ временно недоступен — данные могут устареть."
        warning_level = "warn"

    return {
        "saved_at": saved_at,
        "saved_at_readable": datetime.datetime.fromtimestamp(saved_at, tz=datetime.timezone(datetime.timedelta(hours=5))).strftime("%d.%m.%Y %H:%M") if saved_at else None,
        "rate_date": rate_date,
        "age_hours": age_h,
        "is_weekend": is_weekend,
        "is_after_hours": is_after_hours,
        "warning": warning,
        "warning_level": warning_level,
    }


@router.get("/")
async def get_rates(user_id: int = Depends(get_owner_id)):
    await _ensure_table()
    rates = await _get_cbu_rates()
    saved_at = await _db_saved_at()
    staleness = _staleness_info(saved_at, rates)
    return {
        "rates": rates,
        "source": "ЦБ РУз — cbu.uz",
        "update_schedule": "Каждый рабочий день до 9:00",
        **staleness,
    }


@router.get("/banks")
async def get_bank_rates(user_id: int = Depends(get_owner_id)):
    await _ensure_table()
    cbu_rates = await _get_cbu_rates()
    return {
        "banks": _make_bank_rates(cbu_rates),
        "date": cbu_rates[0]["date"] if cbu_rates else "",
        "note": "Курсы банков рассчитаны на основе ЦБ с типичной маржой",
    }


@router.get("/convert")
async def convert(
    amount: float,
    from_ccy: str = "USD",
    to_ccy: str = "UZS",
    user_id: int = Depends(get_owner_id)
):
    await _ensure_table()
    rates = await _get_cbu_rates()
    rate_map = {r["code"]: r["rate"] for r in rates}
    if to_ccy == "UZS":
        rate = rate_map.get(from_ccy, 1)
        return {"result": round(amount * rate, 2), "rate": rate}
    elif from_ccy == "UZS":
        rate = rate_map.get(to_ccy, 1)
        return {"result": round(amount / rate, 4) if rate else 0, "rate": rate}
    else:
        uzs_from = rate_map.get(from_ccy, 1)
        uzs_to = rate_map.get(to_ccy, 1)
        cross = uzs_from / uzs_to if uzs_to else 0
        return {"result": round(amount * cross, 4), "rate": round(cross, 6)}
