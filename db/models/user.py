from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str] = mapped_column(String(100), nullable=True)
    username: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
    lang: Mapped[str] = mapped_column(String(5), default="ru", server_default="ru")
    pulse_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    daily_report_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    features_version: Mapped[int] = mapped_column(default=0, server_default="0")

    # Статус регистрации: False = нажал /start но не прошёл до конца (нет телефона)
    is_registered: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # Заблокировал ли пользователь бота (получаем через Telegram error при отправке)
    is_bot_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # Когда последний раз нажал /start или написал боту
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=True, default=None)

    def __repr__(self) -> str:
        return f"<User {self.telegram_id} {self.first_name} reg={self.is_registered}>"
