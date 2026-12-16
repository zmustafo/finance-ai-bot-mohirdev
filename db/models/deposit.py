import calendar
from datetime import datetime, date

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


def _add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


class Deposit(Base):
    __tablename__ = "deposits"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    bank_name: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="UZS")
    rate: Mapped[float] = mapped_column(Float, nullable=False)          # % годовых
    term_months: Mapped[int] = mapped_column(nullable=False)
    opened_at: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def closes_at(self) -> date:
        return _add_months(self.opened_at, self.term_months)

    @property
    def interest_earned(self) -> float:
        """Простые проценты за срок вклада."""
        return float(self.amount) * (self.rate / 100) * (self.term_months / 12)

    @property
    def total_at_end(self) -> float:
        return float(self.amount) + self.interest_earned

    def __repr__(self) -> str:
        return f"<Deposit {self.bank_name} {self.amount} @ {self.rate}%>"
