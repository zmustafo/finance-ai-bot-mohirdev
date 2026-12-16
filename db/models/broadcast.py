from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from core.utils.tz import now_tashkent
from db.base import Base


class Broadcast(Base):
    __tablename__ = "broadcasts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))

    # Русский контент (основной)
    text: Mapped[str] = mapped_column(Text)
    photo_url: Mapped[str] = mapped_column(Text, nullable=True)

    # Узбекский контент (опционально)
    text_uz: Mapped[str] = mapped_column(Text, nullable=True)
    photo_url_uz: Mapped[str] = mapped_column(Text, nullable=True)

    # Кнопка «Открыть приложение»
    add_open_button: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    target: Mapped[str] = mapped_column(String(20), default="all", server_default="all")
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100), nullable=True)
    total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sent: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class BroadcastLog(Base):
    __tablename__ = "broadcast_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    broadcast_id: Mapped[int] = mapped_column(Integer, ForeignKey("broadcasts.id"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(String(20))
    error: Mapped[str] = mapped_column(String(300), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
