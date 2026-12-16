import anthropic
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from config.settings import settings
from core.ai.financial_context import build_financial_context
from db.repositories.chat_repo import ChatRepository

router = APIRouter()
_client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


class ChatRequest(BaseModel):
    # Максимум 2000 символов — защита от prompt injection и слива Claude API бюджета.
    # Обычный вопрос «почему я потратил так много на еду?» — ~60 символов.
    message: str = Field(..., min_length=1, max_length=2000)


@router.post("/chat")
async def ai_chat(
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    chat_repo = ChatRepository(db)

    # Сохраняем сообщение пользователя
    await chat_repo.add_message(user_id, "user", body.message)

    # Загружаем историю (последние 30 сообщений) для контекста
    history = await chat_repo.get_history(user_id, limit=30)

    # Строим полный финансовый контекст пользователя
    fin_context = await build_financial_context(user_id, db)

    system = (
        "Ты — персональный финансовый ассистент в приложении Finance AI Bot. "
        "Отвечай на том же языке, на котором пишет пользователь (русский или узбекский). "
        "Будь конкретным, давай практические советы. Используй данные о финансах ниже.\n\n"
        "=== ФИНАНСОВОЕ СОСТОЯНИЕ ПОЛЬЗОВАТЕЛЯ ===\n"
        f"{fin_context}\n"
        "==========================================\n\n"
        "Используй эти данные для точных ответов. Если пользователь спрашивает об расходах, "
        "долгах, кредитах или вкладах — опирайся на реальные цифры выше."
    )

    # Формируем историю для Claude (без текущего сообщения — оно уже добавлено)
    messages = [
        {"role": m.role, "content": m.content}
        for m in history[:-1]  # всё кроме только что добавленного
    ]
    messages.append({"role": "user", "content": body.message})

    response = await _client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1500,
        system=system,
        messages=messages,
    )

    reply = response.content[0].text

    # Сохраняем ответ ассистента
    await chat_repo.add_message(user_id, "assistant", reply)

    return {"reply": reply}


@router.get("/history")
async def get_history(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    chat_repo = ChatRepository(db)
    history = await chat_repo.get_history(user_id, limit=100)
    return [
        {
            "role": m.role,
            "text": m.content,
            "created_at": m.created_at.isoformat(),
        }
        for m in history
    ]


@router.delete("/history")
async def clear_history(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    chat_repo = ChatRepository(db)
    await chat_repo.clear_history(user_id)
    return {"ok": True}
