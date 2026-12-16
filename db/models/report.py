from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class Report(Base):
    __tablename__ = "reports"

    id:           Mapped[int]           = mapped_column(Integer, primary_key=True)
    user_id:      Mapped[int]           = mapped_column(BigInteger, index=True)
    type:         Mapped[str]           = mapped_column(String(20))          # "transactions" | "debts"
    period_label: Mapped[str]           = mapped_column(String(100))         # "Март 2025" | "Алишер"
    date_from:    Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    date_to:      Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    person_name:  Mapped[str|None]      = mapped_column(String(200), nullable=True)
    status:       Mapped[str]           = mapped_column(String(10), default="sent")  # "sent" | "error"
    error_detail: Mapped[str|None]      = mapped_column(Text, nullable=True)
    created_at:   Mapped[datetime]      = mapped_column(DateTime, default=now_tashkent)
