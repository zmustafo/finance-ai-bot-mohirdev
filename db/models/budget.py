from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class Budget(Base):
    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    limit_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)

    # Трекинг уведомлений: "2026-03" — значит в этом месяце уже отправлено
    alerted_80_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    alerted_100_month: Mapped[str | None] = mapped_column(String(7), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<Budget user={self.user_id} {self.category}={self.limit_amount}>"
