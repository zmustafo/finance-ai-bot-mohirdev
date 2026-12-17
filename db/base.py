from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from config.settings import settings

# Значения запросов не попадают в текст ошибок базы (в них текст пользователя); видны только при DEBUG
engine = create_async_engine(settings.database_url, echo=settings.debug, hide_parameters=not settings.debug)
async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


