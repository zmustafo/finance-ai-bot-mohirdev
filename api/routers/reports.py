"""
Роутер отчётов.
POST /api/reports/transactions  — Excel по транзакциям за период
POST /api/reports/debts/{person_name} — Excel по долгу с конкретным человеком
GET  /api/reports/              — история отчётов пользователя
"""
from __future__ import annotations

import re
from datetime import datetime
from html import escape
from typing import Optional

from aiogram.types import BufferedInputFile
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from api.deps import get_owner_id
from core.bot_instance import get_bot
from core.excel.generator import build_credit_report, build_debt_report, build_transaction_report
from core.services import debts as service
from db.base import async_session_maker
from db.repositories.credit_repo import CreditRepository
from db.repositories.report_repo import ReportRepository
from db.repositories.transaction_repo import TransactionRepository

router = APIRouter()


# ── Схемы ──────────────────────────────────────────────────────────────────

def _safe_filename(label: str) -> str:
    """
    Превращает произвольную строку в безопасное имя файла.
    Удаляет всё кроме букв, цифр, пробелов и дефисов. Обрезает до 50 символов.
    Защита от Path Traversal: ../../../etc/passwd → etcpasswd
    """
    cleaned = re.sub(r'[^\w\s\-а-яёА-ЯЁ]', '', label, flags=re.UNICODE)
    return cleaned.strip()[:50].replace(' ', '_') or 'report'


class TransactionReportRequest(BaseModel):
    date_from: str = Field(..., max_length=30)
    date_to: str = Field(..., max_length=30)
    period_label: str = Field(..., min_length=1, max_length=100)
    type_filter: Optional[str] = None
    categories: Optional[list[str]] = None

    @field_validator("type_filter")
    @classmethod
    def validate_type_filter(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("income", "expense"):
            raise ValueError("type_filter must be 'income', 'expense' or null")
        return v

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, v: Optional[list]) -> Optional[list]:
        if v is not None and len(v) > 20:
            raise ValueError("Too many categories (max 20)")
        return v


# ── Хелпер отправки через бота ─────────────────────────────────────────────

async def _send_and_save(
    user_id: int,
    file_bytes: bytes,
    filename: str,
    caption: str,
    report_kwargs: dict,
) -> dict:
    """Отправляет файл в Telegram и сохраняет запись отчёта."""
    status = "sent"
    error_detail = None

    try:
        bot = get_bot()
        await bot.send_document(
            chat_id=user_id,
            document=BufferedInputFile(file_bytes, filename=filename),
            caption=caption,
        )
    except Exception as e:
        status = "error"
        error_detail = str(e)

    async with async_session_maker() as session:
        repo = ReportRepository(session)
        report = await repo.create(
            user_id=user_id,
            status=status,
            error_detail=error_detail,
            **report_kwargs,
        )

    return {"ok": status == "sent", "report_id": report.id, "error": error_detail}


# ── Эндпоинты ──────────────────────────────────────────────────────────────

@router.post("/transactions")
async def create_transaction_report(
    body: TransactionReportRequest,
    user_id: int = Depends(get_owner_id),
):
    try:
        date_from = datetime.fromisoformat(body.date_from.split("T")[0])
        date_to   = datetime.fromisoformat(body.date_to.split("T")[0]).replace(hour=23, minute=59, second=59)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format. Use YYYY-MM-DD")

    async with async_session_maker() as session:
        tx_repo = TransactionRepository(session)
        transactions = await tx_repo.get_all_for_report(
            user_id, date_from, date_to,
            type_filter=body.type_filter or None,
            categories=body.categories or None,
        )

    buf = build_transaction_report(transactions, body.period_label)
    safe_label = _safe_filename(body.period_label)
    filename = f"transactions_{safe_label}.xlsx"

    return await _send_and_save(
        user_id=user_id,
        file_bytes=buf.getvalue(),
        filename=filename,
        caption=f"📊 Отчёт по транзакциям — {escape(body.period_label)}\n"
                f"Всего операций: {len(transactions)}",
        report_kwargs={
            "type": "transactions",
            "period_label": body.period_label,
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@router.post("/debts/{person_name}")
async def create_debt_report(
    person_name: str,
    user_id: int = Depends(get_owner_id),
):
    async with async_session_maker() as session:  # история и долги — как в карточке человека, из сервиса долгов
        transactions = await service.person_history(session, user_id=user_id, person_name=person_name)
        # shortcut: все люди пользователя ради одного, как карточка; при сотнях людей — чтение одного человека в сервисе
        people = await service.list_people(session, user_id=user_id)
    debts = next((list(person.debts) for person in people if person.name == person_name), [])

    if not transactions and not debts:
        raise HTTPException(status_code=404, detail="No data found for this person")

    buf = build_debt_report(person_name, transactions, debts)
    safe_name = _safe_filename(person_name)
    filename = f"debt_{safe_name}.xlsx"

    return await _send_and_save(
        user_id=user_id,
        file_bytes=buf.getvalue(),
        filename=filename,
        caption=f"🤝 Отчёт по долгу — {escape(person_name)}\nОпераций: {len(transactions)}",
        report_kwargs={
            "type": "debts",
            "period_label": person_name,
            "person_name": person_name,
        },
    )


@router.post("/credits")
async def create_credit_report(user_id: int = Depends(get_owner_id)):
    async with async_session_maker() as session:
        credit_repo = CreditRepository(session)
        credits = await credit_repo.get_all(user_id, active_only=False)

    if not credits:
        raise HTTPException(status_code=404, detail="No credits found")

    buf = build_credit_report(credits)
    filename = "credits_report.xlsx"

    return await _send_and_save(
        user_id=user_id,
        file_bytes=buf.getvalue(),
        filename=filename,
        caption=f"🏦 Отчёт по кредитам\nВсего кредитов: {len(credits)}",
        report_kwargs={
            "type": "credits",
            "period_label": "Все кредиты",
        },
    )


@router.get("/")
async def get_report_history(user_id: int = Depends(get_owner_id)):
    async with async_session_maker() as session:
        repo = ReportRepository(session)
        reports = await repo.get_all_by_user(user_id)

    return [
        {
            "id": r.id,
            "type": r.type,
            "period_label": r.period_label,
            "person_name": r.person_name,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in reports
    ]
