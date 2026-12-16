from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.security.field_cipher import EncryptedText
from core.utils.tz import now_tashkent
from db.base import Base


class BotMessage(Base):
    """Лог всех входящих сообщений от пользователей в бот."""
    __tablename__ = "bot_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    message_id: Mapped[int] = mapped_column(Integer, nullable=False)
    message_type: Mapped[str] = mapped_column(String(20), nullable=False)
    # Контент шифруется на уровне приложения — в БД хранится Fernet-ciphertext
    content: Mapped[str] = mapped_column(EncryptedText, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<BotMessage user={self.user_id} type={self.message_type}>"
