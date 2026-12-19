from typing import Annotated

from pydantic import StringConstraints
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram
    bot_token: str

    # AI
    anthropic_api_key: str
    # имя модели Anthropic для всех вызовов ИИ; пробелы по краям обрезаются, пустое AI_MODEL= — ошибка при запуске
    ai_model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = "claude-haiku-4-5-20251001"
    openai_api_key: str = ""            # Whisper (не используется)
    google_credentials_json: str = ""   # Google STT (не используется)
    yandex_stt_api_key: str = ""        # Yandex SpeechKit — uz-UZ + ru-RU

    # Database
    database_url: str

    # App
    webhook_url: str = ""
    webhook_secret: str = ""  # ОБЯЗАТЕЛЬНО задать в переменных окружения — не оставлять пустым!
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    # Адреса или сети доверенных прокси через запятую (например, 10.0.0.0/8): только от них
    # адрес клиента берётся из X-Forwarded-For. Пусто — адрес соединения. Не ставить «*»:
    # тогда адрес задаёт сам клиент.
    forwarded_allow_ips: str = ""
    # В production — DEBUG=false. DEBUG=true: подробный журнал, вывод SQL и CORS для любого сайта;
    # вход в API и тогда только по подписи Telegram (X-Telegram-Init-Data).
    debug: bool = False
    # Ключ шифрования колонок БД (Fernet/AES-128).
    # Генерация: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # КРИТИЧНО: если потерять этот ключ — зашифрованные данные нечитаемы!
    # Храни только в Railway Variables, никогда в коде или репозитории.
    mini_app_url: str = ""
    db_encryption_key: str = ""

    # Admin panel credentials (задать в Railway Variables)
    admin_username: str = "admin"
    admin_password: str = ""   # ОБЯЗАТЕЛЬНО задать в Railway — пустой = панель отключена
    admin_jwt_secret: str = "" # Случайная строка для подписи JWT токенов
    # Секретный slug URL: панель будет на /admin-{slug} вместо /admin
    # Генерация: python -c "import secrets; print(secrets.token_urlsafe(12))"
    # НИКОМУ не сообщать этот slug!
    admin_slug: str = ""
    # IP whitelist через запятую. Пусто = только JWT защита без IP фильтрации
    # Пример: ADMIN_ALLOWED_IPS=203.0.113.10,203.0.113.11
    admin_allowed_ips: str = ""


settings = Settings()
