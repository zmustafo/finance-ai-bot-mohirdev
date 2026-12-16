"""
Обработчик фотографий — OCR чеков.
Фото → Claude Vision → карточка подтверждения → сохранение в БД.
"""
from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.keyboards.confirm import confirm_keyboard
from bot.states.transaction import TransactionConfirm
from core.ai.parser import format_confirmation_text
from core.ai.vision import parse_receipt

router = Router()


_MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB — Telegram допускает до 20 MB, но нам хватит


@router.message(F.photo)
async def handle_photo(message: Message, state: FSMContext, bot: Bot):
    """Принимает фото, пытается распознать чек через Claude Vision."""
    await message.chat.do("typing")

    # Берём фото наибольшего размера
    photo = message.photo[-1]

    # Проверяем размер ДО скачивания — защита от OOM crash
    if photo.file_size and photo.file_size > _MAX_PHOTO_BYTES:
        await message.answer(
            "❌ Фото слишком большое (максимум 5 MB).\n"
            "Попробуй уменьшить качество или напиши сумму текстом."
        )
        return

    # Скачиваем в память с жёстким лимитом
    buf = BytesIO()
    await bot.download(photo.file_id, destination=buf)
    image_bytes = buf.getvalue()

    # Двойная проверка — file_size от Telegram иногда неточный
    if len(image_bytes) > _MAX_PHOTO_BYTES:
        await message.answer("❌ Фото слишком большое. Напиши сумму текстом.")
        return

    try:
        parsed = await parse_receipt(image_bytes)
    except Exception:
        await state.clear()
        await message.answer(
            "❌ Ошибка при обработке фото. Попробуй ещё раз или напиши сумму текстом.",
        )
        return

    op_type = parsed.get("type", "unknown")

    if op_type == "unknown":
        await state.clear()
        await message.answer(
            "🤔 Не удалось распознать чек на фото.\n\n"
            "Убедись что:\n"
            "• Фото чёткое и не размытое\n"
            "• Чек полностью виден на фото\n"
            "• Итоговая сумма читается\n\n"
            "Или напиши сумму текстом, например:\n"
            "<code>Поел в кафе 45000 сум</code>",
            parse_mode="HTML",
        )
        return

    # Сохраняем в FSM и показываем карточку подтверждения
    await state.set_state(TransactionConfirm.waiting_confirm)
    await state.update_data(parsed=parsed)

    confirmation_text = (
        "📷 <b>Чек распознан:</b>\n\n"
        + format_confirmation_text(parsed)
    )

    await message.answer(
        confirmation_text,
        parse_mode="HTML",
        reply_markup=confirm_keyboard("transaction"),
    )
