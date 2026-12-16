"""
Broadcast API — рассылка через Telegram бот.
Поддержка RU + UZ: текст и фото для каждого языка отдельно.
Кнопка «Открыть» на языке пользователя:
  ru → «📱 Открыть приложение»
  uz → «📱 Ilovani ochish»
"""
import asyncio
import base64
import logging
from datetime import timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, delete as sql_delete

from api.routers.admin import require_admin
from config.settings import settings
from core.utils.tz import now_tashkent
from db.base import async_session_maker
from db.models.broadcast import Broadcast, BroadcastLog
from db.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)

_OPEN_BTN: dict[str, str] = {
    "ru": "📱 Открыть приложение",
    "uz": "📱 Ilovani ochish",
    "en": "📱 Open app",
}


# ── Pydantic ───────────────────────────────────────────────────────────────────

class BroadcastCreate(BaseModel):
    title: str
    # RU контент
    text: str
    photo_url: str = ""
    # UZ контент (опционально)
    text_uz: str = ""
    photo_url_uz: str = ""
    target: str = "all"


class BroadcastUpdate(BaseModel):
    title: str | None = None
    text: str | None = None
    photo_url: str | None = None
    text_uz: str | None = None
    photo_url_uz: str | None = None
    target: str | None = None


class TestSendBody(BaseModel):
    broadcast_id: int
    telegram_id: int
    lang: str = "ru"


# ── Helpers ────────────────────────────────────────────────────────────────────

async def _get_recipients(target: str) -> list[int]:
    async with async_session_maker() as session:
        q = select(User.telegram_id).where(User.is_bot_blocked == False)
        if target == "registered":
            q = q.where(User.is_registered == True)
        elif target == "active7d":
            q = q.where(User.last_seen_at >= now_tashkent() - timedelta(days=7))
        elif target == "active30d":
            q = q.where(User.last_seen_at >= now_tashkent() - timedelta(days=30))
        return [row[0] for row in (await session.execute(q)).fetchall()]


def _make_markup(lang: str) -> InlineKeyboardMarkup | None:
    if not settings.mini_app_url:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=_OPEN_BTN.get(lang, _OPEN_BTN["ru"]),
            web_app=WebAppInfo(url=settings.mini_app_url)
        )
    ]])


async def _send_one(bot: Bot, user_id: int, text: str, photo_url: str | None, lang: str = "ru"):
    """Отправить одно сообщение с кнопкой на языке пользователя."""
    markup = _make_markup(lang)
    if photo_url:
        if photo_url.startswith("data:"):
            _, b64data = photo_url.split(",", 1)
            photo = BufferedInputFile(base64.b64decode(b64data), filename="photo.jpg")
        else:
            photo = photo_url
        await bot.send_photo(chat_id=user_id, photo=photo, caption=text,
                             parse_mode="HTML", reply_markup=markup)
    else:
        await bot.send_message(chat_id=user_id, text=text,
                               parse_mode="HTML", reply_markup=markup)


async def _send_broadcast(broadcast_id: int):
    """Рассылка: uz-пользователи получают UZ текст+фото, остальные — RU."""
    bot = Bot(token=settings.bot_token)
    try:
        async with async_session_maker() as session:
            bc = await session.get(Broadcast, broadcast_id)
            if not bc or bc.status != "sending":
                return
            q = select(User.telegram_id, User.lang).where(User.is_bot_blocked == False)
            if bc.target == "registered":
                q = q.where(User.is_registered == True)
            elif bc.target == "active7d":
                q = q.where(User.last_seen_at >= now_tashkent() - timedelta(days=7))
            elif bc.target == "active30d":
                q = q.where(User.last_seen_at >= now_tashkent() - timedelta(days=30))
            recipients = [(row[0], row[1] or "ru") for row in (await session.execute(q)).fetchall()]
            bc.total = len(recipients)
            bc.started_at = now_tashkent()
            await session.commit()

        sent = failed = 0
        for user_id, lang in recipients:
            # Выбираем контент на языке пользователя
            # uz: берём UZ если заполнен, иначе RU
            if lang == "uz" and bc.text_uz:
                msg_text = bc.text_uz
                msg_photo = bc.photo_url_uz or bc.photo_url  # UZ фото или RU как fallback
            else:
                msg_text = bc.text
                msg_photo = bc.photo_url

            try:
                await _send_one(bot, user_id, msg_text, msg_photo, lang)
                status, error = "sent", None
                sent += 1
            except TelegramForbiddenError:
                status, error = "failed", "bot_blocked"
                failed += 1
                async with async_session_maker() as s:
                    u = (await s.execute(
                        select(User).where(User.telegram_id == user_id)
                    )).scalar_one_or_none()
                    if u:
                        u.is_bot_blocked = True
                        await s.commit()
            except Exception as e:
                status, error = "failed", str(e)[:200]
                failed += 1

            async with async_session_maker() as s:
                s.add(BroadcastLog(broadcast_id=broadcast_id, user_id=user_id,
                                   status=status, error=error))
                await s.commit()
            await asyncio.sleep(0.05)

        async with async_session_maker() as s:
            bc = await s.get(Broadcast, broadcast_id)
            bc.status, bc.sent, bc.failed = "done", sent, failed
            bc.finished_at = now_tashkent()
            await s.commit()
        logger.info(f"Broadcast {broadcast_id} done: {sent} sent, {failed} failed")

    except Exception as e:
        logger.error(f"Broadcast {broadcast_id} error: {e}", exc_info=True)
        async with async_session_maker() as s:
            bc = await s.get(Broadcast, broadcast_id)
            if bc:
                bc.status = "failed"
                bc.finished_at = now_tashkent()
                await s.commit()
    finally:
        await bot.session.close()


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("/")
async def create_broadcast(body: BroadcastCreate, admin: str = Depends(require_admin)):
    async with async_session_maker() as session:
        bc = Broadcast(
            title=body.title,
            text=body.text,
            photo_url=body.photo_url or None,
            text_uz=body.text_uz or None,
            photo_url_uz=body.photo_url_uz or None,
            target=body.target, status="draft", created_by=admin,
        )
        session.add(bc)
        await session.commit()
        await session.refresh(bc)
        bc.total = len(await _get_recipients(body.target))
        await session.commit()
        return {"id": bc.id, "status": bc.status, "total": bc.total}


@router.post("/{broadcast_id}/send")
async def send_broadcast(broadcast_id: int, _: str = Depends(require_admin)):
    async with async_session_maker() as session:
        bc = await session.get(Broadcast, broadcast_id)
        if not bc: raise HTTPException(404, "Not found")
        if bc.status != "draft": raise HTTPException(400, f"Status is '{bc.status}'")
        bc.status = "sending"
        await session.commit()
    asyncio.create_task(_send_broadcast(broadcast_id))
    return {"ok": True, "status": "sending"}


@router.patch("/{broadcast_id}")
async def update_broadcast(broadcast_id: int, body: BroadcastUpdate, _: str = Depends(require_admin)):
    async with async_session_maker() as session:
        bc = await session.get(Broadcast, broadcast_id)
        if not bc: raise HTTPException(404, "Not found")
        if bc.status != "draft": raise HTTPException(400, "Только черновики")
        if body.title is not None: bc.title = body.title
        if body.text is not None: bc.text = body.text
        if body.photo_url is not None: bc.photo_url = body.photo_url or None
        if body.text_uz is not None: bc.text_uz = body.text_uz or None
        if body.photo_url_uz is not None: bc.photo_url_uz = body.photo_url_uz or None
        if body.target is not None:
            bc.target = body.target
            bc.total = len(await _get_recipients(body.target))
        await session.commit()
    return {"ok": True}


@router.delete("/{broadcast_id}")
async def delete_broadcast(broadcast_id: int, _: str = Depends(require_admin)):
    async with async_session_maker() as session:
        bc = await session.get(Broadcast, broadcast_id)
        if not bc: raise HTTPException(404, "Not found")
        if bc.status not in ("draft", "failed"): raise HTTPException(400, "Только черновики")
        await session.execute(sql_delete(BroadcastLog).where(BroadcastLog.broadcast_id == broadcast_id))
        await session.delete(bc)
        await session.commit()
    return {"ok": True}


@router.get("/")
async def list_broadcasts(_: str = Depends(require_admin)):
    async with async_session_maker() as session:
        rows = (await session.execute(
            select(Broadcast).order_by(Broadcast.created_at.desc()).limit(50)
        )).scalars().all()
    def iso(v): return v.isoformat() if v else None
    return {"broadcasts": [{
        "id": b.id, "title": b.title, "target": b.target, "status": b.status,
        "total": b.total, "sent": b.sent, "failed": b.failed,
        "has_uz": bool(b.text_uz),
        "created_at": iso(b.created_at), "started_at": iso(b.started_at),
        "finished_at": iso(b.finished_at), "created_by": b.created_by,
        "delivery_rate": round(b.sent / b.total * 100) if b.total else 0,
    } for b in rows]}


@router.get("/audience/count")
async def audience_count(target: str = "all", _: str = Depends(require_admin)):
    return {"target": target, "count": len(await _get_recipients(target))}


@router.get("/audience/users")
async def audience_users(target: str = "all", search: str = "", limit: int = 30,
                         _: str = Depends(require_admin)):
    async with async_session_maker() as session:
        q = select(User).where(User.is_bot_blocked == False)
        if target == "registered": q = q.where(User.is_registered == True)
        elif target == "active7d":
            q = q.where(User.last_seen_at >= now_tashkent() - timedelta(days=7))
        elif target == "active30d":
            q = q.where(User.last_seen_at >= now_tashkent() - timedelta(days=30))
        if search:
            q = q.where(
                (User.first_name.ilike(f"%{search}%")) |
                (User.username.ilike(f"%{search}%")) |
                (User.telegram_id == (int(search) if search.isdigit() else -1))
            )
        q = q.order_by(User.last_seen_at.desc().nullslast()).limit(limit)
        users = (await session.execute(q)).scalars().all()
    return {"users": [{"telegram_id": u.telegram_id,
                       "name": f"{u.first_name or ''} {u.last_name or ''}".strip() or f"User {u.telegram_id}",
                       "username": u.username, "lang": u.lang or "ru"} for u in users]}


@router.get("/{broadcast_id}")
async def get_broadcast(broadcast_id: int, _: str = Depends(require_admin)):
    async with async_session_maker() as session:
        bc = await session.get(Broadcast, broadcast_id)
        if not bc: raise HTTPException(404, "Not found")
        logs_sent = (await session.execute(
            select(BroadcastLog).where(BroadcastLog.broadcast_id == broadcast_id,
                                       BroadcastLog.status == "sent").limit(200)
        )).scalars().all()
        logs_failed = (await session.execute(
            select(BroadcastLog).where(BroadcastLog.broadcast_id == broadcast_id,
                                       BroadcastLog.status == "failed").limit(200)
        )).scalars().all()
        sent_ids = [l.user_id for l in logs_sent]
        failed_ids = [l.user_id for l in logs_failed]
        users_map = {}
        if sent_ids + failed_ids:
            users = (await session.execute(
                select(User).where(User.telegram_id.in_(sent_ids + failed_ids))
            )).scalars().all()
            users_map = {u.telegram_id: u for u in users}

    def ui(uid):
        u = users_map.get(uid)
        nm = f"{u.first_name or ''} {u.last_name or ''}".strip() if u else f"User {uid}"
        return {"telegram_id": uid, "name": nm or f"User {uid}",
                "username": u.username if u else None, "lang": (u.lang or "ru") if u else "ru"}
    def iso(v): return v.isoformat() if v else None
    dur = int((bc.finished_at - bc.started_at).total_seconds()) if bc.started_at and bc.finished_at else None
    return {
        "id": bc.id, "title": bc.title,
        "text": bc.text, "photo_url": bc.photo_url,
        "text_uz": bc.text_uz, "photo_url_uz": bc.photo_url_uz,
        "target": bc.target, "status": bc.status, "total": bc.total,
        "sent": bc.sent, "failed": bc.failed, "has_uz": bool(bc.text_uz),
        "delivery_rate": round(bc.sent / bc.total * 100) if bc.total else 0,
        "created_at": iso(bc.created_at), "started_at": iso(bc.started_at),
        "finished_at": iso(bc.finished_at), "duration_sec": dur, "created_by": bc.created_by,
        "sent_users": [ui(uid) for uid in sent_ids[:100]],
        "failed_users": [ui(uid) for uid in failed_ids[:100]],
    }


@router.post("/test-send")
async def test_send(body: TestSendBody, _: str = Depends(require_admin)):
    async with async_session_maker() as session:
        bc = await session.get(Broadcast, body.broadcast_id)
        if not bc: raise HTTPException(404, "Not found")
        lang = body.lang
        user = (await session.execute(
            select(User).where(User.telegram_id == body.telegram_id)
        )).scalar_one_or_none()
        if user and user.lang:
            lang = user.lang

    # Выбираем контент по языку
    if lang == "uz" and bc.text_uz:
        msg_text = bc.text_uz
        msg_photo = bc.photo_url_uz or bc.photo_url
    else:
        msg_text = bc.text
        msg_photo = bc.photo_url

    bot = Bot(token=settings.bot_token)
    try:
        await _send_one(bot, body.telegram_id, msg_text, msg_photo, lang)
        return {"ok": True, "message": f"Отправлено ({lang}): {body.telegram_id}",
                "lang": lang, "button_text": _OPEN_BTN.get(lang, _OPEN_BTN["ru"])}
    except TelegramForbiddenError:
        raise HTTPException(400, "Пользователь заблокировал бота")
    except Exception as e:
        raise HTTPException(400, str(e))
    finally:
        await bot.session.close()
