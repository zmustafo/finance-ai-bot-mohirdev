from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.report import Report


class ReportRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: int,
        type: str,
        period_label: str,
        status: str = "sent",
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        person_name: Optional[str] = None,
        error_detail: Optional[str] = None,
    ) -> Report:
        report = Report(
            user_id=user_id,
            type=type,
            period_label=period_label,
            status=status,
            date_from=date_from,
            date_to=date_to,
            person_name=person_name,
            error_detail=error_detail,
        )
        self.session.add(report)
        await self.session.commit()
        await self.session.refresh(report)
        return report

    async def get_all_by_user(self, user_id: int, limit: int = 50) -> list[Report]:
        result = await self.session.execute(
            select(Report)
            .where(Report.user_id == user_id)
            .order_by(Report.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
