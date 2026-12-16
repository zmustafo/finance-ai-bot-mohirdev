from datetime import datetime, date

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    emoji: Mapped[str] = mapped_column(String(10), default="🎯")
    target: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    saved: Mapped[float] = mapped_column(Numeric(18, 2), default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="UZS")
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def pct(self) -> int:
        if not self.target or self.target == 0:
            return 0
        return min(100, int(float(self.saved) / float(self.target) * 100))

    def __repr__(self) -> str:
        return f"<Goal {self.title} {self.saved}/{self.target}>"
