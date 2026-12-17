"""
IDS — Intrusion Detection System.

Что делает:
  1. Считает подозрительные события по IP и user_id
  2. Автоматически блокирует IP после N неудачных попыток авторизации
  3. Детектирует сканирование honeypot-эндпоинтов
  4. Ведёт журнал событий безопасности в памяти (+ опционально в БД)
  5. Экспонирует функции для проверки блокировки

Архитектура:
  - Всё in-memory (defaultdict + deque) — без зависимости от БД
  - Даже если БД недоступна, IDS продолжает работать
  - Это ключевой принцип "не зависеть от БД" для безопасности
"""
import logging
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# ── Конфигурация ─────────────────────────────────────────────────────────────
_AUTH_FAIL_LIMIT = 30          # блокировать IP после 30 провалов (было 10)
_AUTH_FAIL_WINDOW_SEC = 300    # за 5 минут
_BLOCK_DURATION_SEC = 900      # блокировка на 15 минут (было 1 час)

_HONEYPOT_BLOCK_SEC = 86400    # попал в honeypot → блок на 24 часа
_SCAN_LIMIT = 3                # N обращений к несуществующим URL → блок
_SCAN_WINDOW_SEC = 60          # за минуту

MAX_TRACKED_IPS = 10_000       # предел адресов в каждом словаре: память не растёт с каждым новым адресом
_SWEEP_EVERY_SEC = 60          # так часто удаляем записи старше их окна
_next_sweep = 0.0

# ── Хранилища (всё в памяти, не в БД) ────────────────────────────────────────

@dataclass
class _BlockRecord:
    blocked_until: float
    reason: str


# IP → список timestamp неудачных авторизаций
_auth_failures: dict[str, deque] = defaultdict(lambda: deque(maxlen=50))

# IP → BlockRecord
_blocked_ips: dict[str, _BlockRecord] = {}

# IP → список timestamp 404/honeypot обращений
_scan_hits: dict[str, deque] = defaultdict(lambda: deque(maxlen=20))

# Счётчик событий для метрик
_event_counts: dict[str, int] = defaultdict(int)


# ── Память ограничена ────────────────────────────────────────────────────────

def forget_stale(store: dict, now: float, window: float) -> None:
    """Удаляет адреса, у которых последнее событие старше окна (значения — времена событий по порядку)."""
    for key in [k for k, times in store.items() if not times or now - times[-1] >= window]:
        del store[key]


def forget_oldest(store: dict) -> None:
    """Сверх MAX_TRACKED_IPS удаляет самые давние адреса: словарь помнит порядок добавления."""
    while len(store) > MAX_TRACKED_IPS:
        del store[next(iter(store))]


def _sweep(now: float) -> None:
    """Раз в минуту удаляет из словарей IDS записи старше их окна и истёкшие блокировки."""
    global _next_sweep
    if now < _next_sweep:
        return
    _next_sweep = now + _SWEEP_EVERY_SEC
    forget_stale(_auth_failures, now, _AUTH_FAIL_WINDOW_SEC)
    forget_stale(_scan_hits, now, _SCAN_WINDOW_SEC)
    for ip in [ip for ip, record in _blocked_ips.items() if record.blocked_until <= now]:
        del _blocked_ips[ip]


# ── Публичный API ─────────────────────────────────────────────────────────────

def is_blocked(ip: str) -> tuple[bool, str]:
    """
    Возвращает (заблокирован, причина).
    Railway internal IPs (100.64.x.x) никогда не блокируются.
    """
    _sweep(time.time())
    # RFC 6598 — Carrier-grade NAT, используется Railway внутри
    if ip.startswith("100.64.") or ip.startswith("127.") or ip == "::1":
        return False, ""
    record = _blocked_ips.get(ip)
    if not record:
        return False, ""
    if time.time() > record.blocked_until:
        del _blocked_ips[ip]
        logger.info("IDS: block expired for %s", ip)
        return False, ""
    return True, record.reason


def record_auth_failure(ip: str) -> None:
    """
    Фиксирует неудачную попытку авторизации.
    Блокирует IP если превышен лимит за окно времени.
    """
    now = time.time()
    _sweep(now)

    # Считаем только свежие попытки; адрес — в конец словаря, давние — в начале
    recent = [t for t in _auth_failures.pop(ip, ()) if now - t < _AUTH_FAIL_WINDOW_SEC] + [now]
    _auth_failures[ip] = deque(recent, maxlen=50)
    forget_oldest(_auth_failures)
    _event_counts["auth_failure"] += 1

    if len(recent) >= _AUTH_FAIL_LIMIT:
        _block_ip(ip, "Too many failed auth attempts", _BLOCK_DURATION_SEC)


def record_honeypot_hit(ip: str, trap: str) -> None:
    """
    Любое обращение к honeypot-эндпоинту = немедленная долгосрочная блокировка.
    Нормальный пользователь никогда не обратится к /api/admin, /phpMyAdmin и т.д.
    trap — сработавшая ловушка (адрес из списка или признак вроде .php), а не адрес запроса.
    """
    logger.warning("IDS: HONEYPOT HIT from %s → %s", ip, trap)
    _event_counts["honeypot_hit"] += 1
    _block_ip(ip, f"Honeypot triggered: {trap}", _HONEYPOT_BLOCK_SEC)


def record_scan_hit(ip: str) -> None:
    """
    Фиксирует обращение к несуществующему пути.
    Блокирует если IP слишком активно сканирует.
    """
    now = time.time()
    _sweep(now)
    recent = [t for t in _scan_hits.pop(ip, ()) if now - t < _SCAN_WINDOW_SEC] + [now]
    _scan_hits[ip] = deque(recent, maxlen=20)
    forget_oldest(_scan_hits)
    _event_counts["scan_hit"] += 1

    if len(recent) >= _SCAN_LIMIT:
        _block_ip(ip, "URL scanning detected", _BLOCK_DURATION_SEC)


def get_stats() -> dict:
    """Статистика IDS — для мониторинга."""
    now = time.time()
    active_blocks = {
        ip: {"reason": r.reason, "expires_in_sec": int(r.blocked_until - now)}
        for ip, r in _blocked_ips.items()
        if r.blocked_until > now
    }
    return {
        "active_blocks": len(active_blocks),
        "blocked_ips": active_blocks,
        "event_counts": dict(_event_counts),
    }


def unblock_ip(ip: str) -> bool:
    """Ручное снятие блокировки (для admin)."""
    if ip in _blocked_ips:
        del _blocked_ips[ip]
        logger.info("IDS: manually unblocked %s", ip)
        return True
    return False


# ── Внутренние ────────────────────────────────────────────────────────────────

def _block_ip(ip: str, reason: str, duration: int) -> None:
    until = time.time() + duration
    _blocked_ips.pop(ip, None)
    _blocked_ips[ip] = _BlockRecord(blocked_until=until, reason=reason)
    forget_oldest(_blocked_ips)
    logger.warning(
        "IDS: BLOCKED %s for %ds — %s | active_blocks=%d",
        ip, duration, reason, len(_blocked_ips),
    )
    _event_counts["block"] += 1
