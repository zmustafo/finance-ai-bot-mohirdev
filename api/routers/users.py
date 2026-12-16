"""
API для настроек пользователя (уведомления и т.д.).
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.repositories.user_repo import UserRepository

router = APIRouter()


class UserSettingsUpdate(BaseModel):
    pulse_enabled: bool | None = None
    daily_report_enabled: bool | None = None
    onboarding_done: bool | None = None
    # lang: только ru или uz — whitelist через Literal
    lang: Literal["ru", "uz"] | None = None
    # features_version намеренно убран — служебное поле, не должно меняться клиентом


class UserSettingsResponse(BaseModel):
    pulse_enabled: bool
    daily_report_enabled: bool
    onboarding_done: bool
    features_version: int
    lang: str


@router.get("/settings", response_model=UserSettingsResponse)
async def get_settings(
    user_id: int = Depends(get_owner_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepository(db)
    user = await repo.get_by_telegram_id(user_id)
    if user is None:
        return UserSettingsResponse(pulse_enabled=False, daily_report_enabled=False, onboarding_done=False, features_version=0, lang="ru")
    return UserSettingsResponse(
        pulse_enabled=user.pulse_enabled,
        daily_report_enabled=user.daily_report_enabled,
        onboarding_done=user.onboarding_done,
        features_version=user.features_version,
        lang=user.lang or "ru",
    )


@router.patch("/settings")
async def update_settings(
    body: UserSettingsUpdate,
    user_id: int = Depends(get_owner_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepository(db)
    await repo.update_settings(
        user_id,
        pulse_enabled=body.pulse_enabled,
        daily_report_enabled=body.daily_report_enabled,
        onboarding_done=body.onboarding_done,
        lang=body.lang,
        # features_version не передаём — только через внутреннюю логику
    )
    return {"ok": True}
