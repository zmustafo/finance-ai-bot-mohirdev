from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class DebtLinkRole(str, Enum):
    ISSUE = "issue"          # выдача долга
    REPAYMENT = "repayment"  # возврат
    LEGACY = "legacy"        # погашено раньше, операция не нашлась (перенос старых записей)


class DebtLink(Base):
    """Сколько операции пришлось на долг; одна операция может гасить несколько долгов.

    Пишет и пересчитывает только сервис core/services/debts.py (docs/ARCHITECTURE.md, раздел 3).
    """

    __tablename__ = "debt_links"
    # База сама отказывает в неверной связи, кто бы её ни писал. create_all уже созданную таблицу не меняет:
    # ограничения входят до первой выкладки (вопрос 32).
    __table_args__ = (
        UniqueConstraint("debt_id", "transaction_id"),
        CheckConstraint("amount > 0", name="debt_links_amount_positive"),
        CheckConstraint("role IN (" + ", ".join(f"'{role.value}'" for role in DebtLinkRole) + ")",
                        name="debt_links_role_known"),
        CheckConstraint("(role = 'legacy') = (transaction_id IS NULL)", name="debt_links_legacy_without_operation"),
        Index("debt_links_one_issue_per_debt", "debt_id", unique=True, postgresql_where=text("role = 'issue'")),
        Index("debt_links_one_legacy_per_debt", "debt_id", unique=True, postgresql_where=text("role = 'legacy'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    debt_id: Mapped[int] = mapped_column(ForeignKey("debts.id"), nullable=False, index=True)
    # пусто только у legacy
    transaction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("transactions.id"), index=True)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)

    def __repr__(self) -> str:
        return f"<DebtLink {self.role} debt={self.debt_id} tx={self.transaction_id} {self.amount}>"
