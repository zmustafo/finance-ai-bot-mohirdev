from datetime import datetime
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.utils.tz import now_tashkent
from db.models.user import User


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def is_registered(self, telegram_id: int) -> bool:
        """Полностью зарегистрирован (прошёл онбординг с телефоном)."""
        user = await self.get_by_telegram_id(telegram_id)
        return user is not None and user.is_registered

    async def upsert_from_start(
        self,
        telegram_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        username: str | None = None,
        lang: str = "ru",
    ) -> User:
        """
        Вызывается при нажатии /start.
        Если пользователь новый — создаёт запись с is_registered=False.
        Если уже есть — обновляет имя/username и last_seen_at.
        """
        now = now_tashkent()
        existing = await self.get_by_telegram_id(telegram_id)
        if existing:
            # Обновляем данные и снимаем флаг блокировки (раз написал — не заблокирован)
            await self.session.execute(
                update(User).where(User.telegram_id == telegram_id).values(
                    first_name=first_name,
                    last_name=last_name,
                    username=username,
                    last_seen_at=now,
                    is_bot_blocked=False,
                )
            )
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        user = User(
            telegram_id=telegram_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
            lang=lang,
            is_registered=False,  # телефон ещё не подтверждён
            is_bot_blocked=False,
            last_seen_at=now,
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def complete_registration(
        self,
        telegram_id: int,
        phone: str,
        first_name: str | None = None,
        last_name: str | None = None,
        username: str | None = None,
        lang: str = "ru",
    ) -> User:
        """
        Вызывается когда пользователь поделился телефоном.
        Помечает пользователя как полностью зарегистрированного.
        """
        now = now_tashkent()
        existing = await self.get_by_telegram_id(telegram_id)
        if existing:
            await self.session.execute(
                update(User).where(User.telegram_id == telegram_id).values(
                    phone=phone,
                    first_name=first_name,
                    last_name=last_name,
                    username=username,
                    lang=lang,
                    is_registered=True,
                    is_bot_blocked=False,
                    last_seen_at=now,
                )
            )
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        # На случай если upsert_from_start не был вызван
        user = User(
            telegram_id=telegram_id,
            phone=phone,
            first_name=first_name,
            last_name=last_name,
            username=username,
            lang=lang,
            is_registered=True,
            is_bot_blocked=False,
            last_seen_at=now,
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def mark_bot_blocked(self, telegram_id: int) -> None:
        """Пользователь заблокировал бота — фиксируем."""
        await self.session.execute(
            update(User).where(User.telegram_id == telegram_id).values(
                is_bot_blocked=True
            )
        )
        await self.session.commit()

    async def mark_last_seen(self, telegram_id: int) -> None:
        """Обновляет last_seen_at при любом сообщении от пользователя."""
        await self.session.execute(
            update(User).where(User.telegram_id == telegram_id).values(
                last_seen_at=now_tashkent(),
                is_bot_blocked=False,
            )
        )
        await self.session.commit()

    async def update_settings(
        self,
        telegram_id: int,
        *,
        pulse_enabled: bool | None = None,
        daily_report_enabled: bool | None = None,
        onboarding_done: bool | None = None,
        features_version: int | None = None,
        lang: str | None = None,
    ) -> None:
        values: dict = {}
        if pulse_enabled is not None:
            values["pulse_enabled"] = pulse_enabled
        if daily_report_enabled is not None:
            values["daily_report_enabled"] = daily_report_enabled
        if onboarding_done is not None:
            values["onboarding_done"] = onboarding_done
        if features_version is not None:
            values["features_version"] = features_version
        if lang is not None:
            values["lang"] = lang
        if not values:
            return
        await self.session.execute(
            update(User).where(User.telegram_id == telegram_id).values(**values)
        )
        await self.session.commit()
