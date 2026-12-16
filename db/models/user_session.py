from datetime import datetime
from sqlalchemy import BigInteger, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from core.utils.tz import now_tashkent
from db.base import Base


class UserSession(Base):
    """Трекинг сессий пользователя в мини-аппе."""
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent, nullable=False)
    last_ping_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent, nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    # Длительность в секундах (заполняется при закрытии или таймауте)
    duration_sec: Mapped[int] = mapped_column(Integer, nullable=True)
    # Страница с которой начали
    entry_page: Mapped[str] = mapped_column(String(50), nullable=True)

    def __repr__(self) -> str:
        return f"<UserSession user={self.user_id} dur={self.duration_sec}s>"
