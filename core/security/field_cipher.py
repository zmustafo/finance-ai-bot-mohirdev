"""
Шифрование чувствительных колонок БД на уровне приложения.

Концепция "Zero-Trust DB":
  Даже если хакер получил дамп базы данных целиком —
  он видит только зашифрованные блобы, бесполезные без DB_ENCRYPTION_KEY.
  Ключ хранится ТОЛЬКО в переменных окружения (Railway), никогда в коде или БД.

Как это работает:
  - Данные шифруются ПЕРЕД записью в БД (в Python, в памяти)
  - Данные расшифровываются ПОСЛЕ чтения из БД
  - В PostgreSQL хранятся строки вида: "gAAAAAB..." (Fernet ciphertext)
  - Поля НЕ шифруются если они используются в WHERE/JOIN (person_name, category)

Алгоритм: AES-128-CBC + HMAC-SHA256 (Fernet из cryptography)
"""
import base64
import logging
import os

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import types

logger = logging.getLogger(__name__)

# ── Инициализация ключа ───────────────────────────────────────────────────────

def _load_or_generate_key() -> bytes:
    """
    Загружает ключ из DB_ENCRYPTION_KEY или генерирует новый (только для dev).
    В production DB_ENCRYPTION_KEY ОБЯЗАТЕЛЕН — без него данные нечитаемы.
    """
    raw = os.environ.get("DB_ENCRYPTION_KEY", "")
    if raw:
        try:
            key = base64.urlsafe_b64decode(raw.encode())
            if len(key) == 32:
                return base64.urlsafe_b64encode(key)
            return raw.encode()
        except Exception:
            return raw.encode()

    # Ключ не задан — генерируем ephemeral (только для локальной разработки)
    # После перезапуска старые данные нечитаемы — это нормально для dev
    logger.warning(
        "DB_ENCRYPTION_KEY не задан! Генерирую временный ключ. "
        "В production задай DB_ENCRYPTION_KEY в переменных окружения."
    )
    return Fernet.generate_key()


_KEY: bytes = _load_or_generate_key()
_fernet: Fernet = Fernet(_KEY)


def encrypt(value: str) -> str:
    """Шифрует строку. Возвращает base64-строку Fernet-токена."""
    return _fernet.encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    """
    Расшифровывает строку.
    Если строка не зашифрована (legacy plaintext) — возвращает как есть.
    Это нужно для плавной миграции существующих данных.
    """
    try:
        return _fernet.decrypt(value.encode()).decode()
    except (InvalidToken, Exception):
        # Данные были записаны до включения шифрования — возвращаем plaintext
        return value


# ── SQLAlchemy TypeDecorator ──────────────────────────────────────────────────

class EncryptedText(types.TypeDecorator):
    """
    SQLAlchemy тип для автоматического шифрования/дешифрования.

    Использование в модели:
        content: Mapped[str] = mapped_column(EncryptedText, nullable=False)

    Шифрование прозрачно для репозиториев — они работают с обычными строками.
    В PostgreSQL хранится: "gAAAAAB..." вместо реального текста.

    ВАЖНО: Не использовать для полей, которые используются в WHERE-запросах
    (person_name, category и т.д.) — зашифрованные значения несравнимы.
    """
    impl = types.Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Вызывается перед записью в БД — шифруем."""
        if value is None:
            return None
        return encrypt(str(value))

    def process_result_value(self, value, dialect):
        """Вызывается после чтения из БД — расшифровываем."""
        if value is None:
            return None
        return decrypt(value)


def get_fernet_key_for_env() -> str:
    """
    Генерирует новый Fernet ключ для вставки в .env.
    Вызови один раз: python -c "from core.security.field_cipher import get_fernet_key_for_env; print(get_fernet_key_for_env())"
    """
    return Fernet.generate_key().decode()
