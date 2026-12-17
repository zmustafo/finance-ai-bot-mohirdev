from datetime import datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from core.utils.tz import now_tashkent
from db.base import Base


class DebtMigrationLog(Base):
    """Журнал переноса старых записей: что создал и что связал каждый запуск db/migrate_old_debts.py — для отката
    по метке. Пишет только скрипт переноса (docs/ARCHITECTURE.md, раздел 3, «Старые записи»)."""

    __tablename__ = "debt_migration_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # метка запуска
    # link, debt — созданы запуском; old_debt, operation — старые строки, которые он связал
    action: Mapped[str] = mapped_column(String(10), nullable=False)
    row_id: Mapped[int] = mapped_column(nullable=False)  # номер связи, долга или операции
    state: Mapped[dict] = mapped_column(JSON, nullable=False)  # значения строки после запуска — их сверяет откат
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_tashkent)

    def __repr__(self) -> str:
        return f"<DebtMigrationLog {self.label} {self.action} {self.row_id}>"
