from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.chat_message import ChatMessage


class ChatRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_history(self, user_id: int, limit: int = 40) -> list[ChatMessage]:
        """Последние N активных сообщений, от старых к новым."""
        result = await self.session.execute(
            select(ChatMessage)
            .where(ChatMessage.user_id == user_id, ChatMessage.is_active == True)
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
        )
        messages = list(result.scalars().all())
        return list(reversed(messages))

    async def add_message(self, user_id: int, role: str, content: str) -> ChatMessage:
        msg = ChatMessage(user_id=user_id, role=role, content=content)
        self.session.add(msg)
        await self.session.commit()
        await self.session.refresh(msg)
        return msg

    async def clear_history(self, user_id: int) -> None:
        """Деактивирует всю историю — данные остаются в БД."""
        await self.session.execute(
            update(ChatMessage)
            .where(ChatMessage.user_id == user_id, ChatMessage.is_active == True)
            .values(is_active=False)
        )
        await self.session.commit()
