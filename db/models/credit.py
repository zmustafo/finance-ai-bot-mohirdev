from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class Credit(Base):
    __tablename__ = "credits"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    bank_name: Mapped[str] = mapped_column(String(200), nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(15, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(15, 2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="UZS")
    interest_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=True)  # % годовых
    duration_months: Mapped[int] = mapped_column(nullable=False)
    monthly_payment: Mapped[float] = mapped_column(Numeric(15, 2), nullable=True)
    start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    next_payment_date: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)

    @property
    def remaining_amount(self) -> float:
        return float(self.total_amount) - float(self.paid_amount)

    @property
    def paid_months(self) -> int:
        if not self.monthly_payment or self.monthly_payment == 0:
            return 0
        return int(float(self.paid_amount) / float(self.monthly_payment))

    def __repr__(self) -> str:
        return f"<Credit {self.bank_name} {self.total_amount} {self.currency}>"
