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


# ── Публичный API ─────────────────────────────────────────────────────────────

def is_blocked(ip: str) -> tuple[bool, str]:
    """
    Возвращает (заблокирован, причина).
    Railway internal IPs (100.64.x.x) никогда не блокируются.
    """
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
    q = _auth_failures[ip]
    q.append(now)

    # Считаем только свежие попытки
    recent = [t for t in q if now - t < _AUTH_FAIL_WINDOW_SEC]
    _auth_failures[ip] = deque(recent, maxlen=50)
    _event_counts["auth_failure"] += 1

    if len(recent) >= _AUTH_FAIL_LIMIT:
        _block_ip(ip, "Too many failed auth attempts", _BLOCK_DURATION_SEC)


def record_honeypot_hit(ip: str, path: str) -> None:
    """
    Любое обращение к honeypot-эндпоинту = немедленная долгосрочная блокировка.
    Нормальный пользователь никогда не обратится к /api/admin, /phpMyAdmin и т.д.
    """
    logger.warning("IDS: HONEYPOT HIT from %s → %s", ip, path)
    _event_counts["honeypot_hit"] += 1
    _block_ip(ip, f"Honeypot triggered: {path}", _HONEYPOT_BLOCK_SEC)


def record_scan_hit(ip: str, path: str) -> None:
    """
    Фиксирует обращение к несуществующему пути.
    Блокирует если IP слишком активно сканирует.
    """
    now = time.time()
    q = _scan_hits[ip]
    q.append(now)
    recent = [t for t in q if now - t < 60]  # 60 сек окно
    _scan_hits[ip] = deque(recent, maxlen=20)
    _event_counts["scan_hit"] += 1

    if len(recent) >= _SCAN_LIMIT:
        _block_ip(ip, f"URL scanning detected (last: {path})", _BLOCK_DURATION_SEC)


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
    _blocked_ips[ip] = _BlockRecord(blocked_until=until, reason=reason)
    logger.warning(
        "IDS: BLOCKED %s for %ds — %s | active_blocks=%d",
        ip, duration, reason, len(_blocked_ips),
    )
    _event_counts["block"] += 1
