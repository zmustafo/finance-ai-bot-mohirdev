"""
Голосовой ввод только через Yandex SpeechKit.
Отправляем параллельно uz-UZ и ru-RU — Claude выбирает лучший результат.
"""
import asyncio
import logging
from html import escape

import httpx
from aiogram import F, Router
from aiogram.types import Message
from aiogram.fsm.context import FSMContext

from bot.handlers.debts import open_debt_names
from bot.keyboards.confirm import confirm_keyboard
from bot.states.transaction import TransactionConfirm
from core.ai.parser import format_confirmation_text, parse_text
from config.settings import settings

logger = logging.getLogger(__name__)
router = Router()

_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"


async def _stt(audio: bytes, lang: str) -> str:
    """Один запрос к Yandex STT."""
    headers = {
        "Authorization": f"Api-Key {settings.yandex_stt_api_key}",
        "Content-Type": "application/octet-stream",
    }
    params = {"lang": lang, "format": "oggopus", "sampleRateHertz": 48000}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(_URL, params=params, headers=headers, content=audio)
            r.raise_for_status()
            return r.json().get("result", "").strip()
    except Exception as e:
        logger.warning(f"Yandex STT {lang} error: {e}")
        return ""

@router.message(F.voice)
async def handle_voice_message(message: Message, state: FSMContext):
    """Голосовой ввод через Yandex STT (uz-UZ + ru-RU параллельно)."""
    if not settings.yandex_stt_api_key:
        await message.answer("🎤 Голосовой ввод не настроен. Напиши текстом 👇")
        return

    await message.chat.do("record_voice")

    try:
        # Скачиваем аудио
        voice = message.voice
        file = await message.bot.get_file(voice.file_id)
        fb = await message.bot.download_file(file.file_path)
        audio = fb.read() if hasattr(fb, 'read') else bytes(fb)

        await message.chat.do("typing")

        # Параллельно uz-UZ и ru-RU
        uz, ru = await asyncio.gather(
            _stt(audio, "uz-UZ"),
            _stt(audio, "ru-RU"),
        )
        # текст пользователя в журнал не пишем — только длину результатов
        logger.info("STT: uz=%d ru=%d chars", len(uz), len(ru))

        if not uz and not ru:
            await message.answer("🎤 Не смог разобрать. Говори чётче или напиши текстом 👇")
            return

        # Показываем пользователю ВСЕГДА кириллический ru результат если он есть
        # uz-UZ часто даёт латиницу/мусор — не показываем его пользователю
        display = ru if ru else uz

        await message.answer(f"🎤 <b>Распознал:</b> <i>{escape(display)}</i>", parse_mode="HTML")

        # Передаём оба варианта Claude — он выберет где финансовый смысл
        if uz and ru and uz.lower() != ru.lower():
            combined = f"{uz}\n{ru}"
        else:
            combined = uz or ru

        parsed = await parse_text(combined, names=await open_debt_names(message.from_user.id))
        op_type = parsed.get("type", "unknown")

        if op_type in ("unknown", "debt_return"):  # debt_return: карточки и записи возврата пока нет (шаг C5)
            await message.answer(
                f"🤔 Не смог определить операцию:\n«{escape(display)}»\n\n"
                "Попробуй иначе:\n"
                "🎤 <i>«На такси потратил 20 тысяч»</i>\n"
                "🎤 <i>«Taksiga 35 ming to'ladim»</i>\n"
                "🎤 <i>«Зарплата три миллиона»</i>",
                parse_mode="HTML",
            )
            return

        await state.set_state(TransactionConfirm.waiting_confirm)
        await state.update_data(parsed=parsed)
        item_type = "transaction" if op_type in ("expense", "income") else "debt"
        await message.answer(
            format_confirmation_text(parsed),
            parse_mode="HTML",
            reply_markup=confirm_keyboard(item_type),
        )

    except Exception as e:
        logger.error(f"Voice error: {e}", exc_info=True)
        err = str(e)
        if "429" in err or "quota" in err.lower():
            await message.answer("🎤 Лимит запросов Yandex. Попробуй позже.")
        elif "401" in err or "403" in err:
            await message.answer("🎤 Ошибка ключа Yandex.")
        else:
            await message.answer("❌ Ошибка распознавания. Напиши текстом 👇")
