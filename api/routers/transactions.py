from datetime import datetime
from datetime import date as DateType
from decimal import Decimal
from typing import Optional

from core.utils.tz import now_tashkent, today_tashkent

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import call_debt_service, get_db, get_owner_id
from core.services import debts as debt_service
from db.models import DebtLink
from db.models.transaction import Transaction as TxModel
from db.repositories.transaction_repo import TransactionRepository

router = APIRouter()

_ALLOWED_TYPES = {"income", "expense"}
_ALLOWED_CURRENCIES = {"UZS", "USD", "EUR", "RUB"}
# Максимум ~1 млрд UZS (~$80k). Защита от случайных/злонамеренных значений.
_MAX_AMOUNT = 1_000_000_000


class TransactionCreate(BaseModel):
    type: str
    amount: float = Field(..., gt=0, le=_MAX_AMOUNT)
    currency: str = "UZS"
    category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    date: Optional[DateType] = None

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        if v not in _ALLOWED_TYPES:
            raise ValueError(f"type must be one of {_ALLOWED_TYPES}")
        return v

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        if v not in _ALLOWED_CURRENCIES:
            raise ValueError(f"currency must be one of {_ALLOWED_CURRENCIES}")
        return v


@router.get("/")
async def list_transactions(
    limit: int = Query(50, le=200),
    offset: int = 0,
    type_filter: Optional[str] = None,
    category: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = TransactionRepository(db)
    df = datetime.fromisoformat(date_from) if date_from else None
    dt = datetime.fromisoformat(date_to) if date_to else None
    txs = await repo.get_all(user_id, limit, offset, type_filter, category, df, dt)
    return [
        {
            "id": tx.id,
            "type": tx.type,
            "amount": float(tx.amount),
            "currency": tx.currency,
            "category": tx.category,
            "description": tx.description,
            "date": tx.date.isoformat(),
        }
        for tx in txs
    ]


@router.post("/")
async def create_transaction(
    body: TransactionCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = TransactionRepository(db)
    tx = await repo.create(
        user_id=user_id,
        type=body.type,
        amount=body.amount,
        currency=body.currency,
        category=body.category,
        description=body.description,
        source="mini_app",
        date=datetime.combine(body.date or today_tashkent(), datetime.min.time()),
    )
    return {
        "id": tx.id,
        "type": tx.type,
        "amount": float(tx.amount),
        "currency": tx.currency,
        "category": tx.category,
        "description": tx.description,
        "date": tx.date.isoformat(),
    }


class TransactionUpdate(BaseModel):
    type: Optional[str] = None
    amount: Optional[Decimal] = Field(None, gt=0, le=_MAX_AMOUNT, decimal_places=2)  # без float: копейки целы
    currency: Optional[str] = None
    category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    date: Optional[DateType] = None

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in _ALLOWED_TYPES:
            raise ValueError(f"type must be one of {_ALLOWED_TYPES}")
        return v

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in _ALLOWED_CURRENCIES:
            raise ValueError(f"currency must be one of {_ALLOWED_CURRENCIES}")
        return v


@router.put("/{tx_id}")
async def update_transaction(
    tx_id: int,
    body: TransactionUpdate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Правка операции. Связанную с долгом правит сервис долгов: долги пересчитываются (F19), его отказ — 409
    с его текстом; без связей — прежний путь. Чужая, несуществующая или снятая — 404."""
    # exclude_unset=True: только явно переданные поля (description=null очищает); null у type, amount, currency
    # и date — «не менять»: в базе эти поля не пустые, а сервис счёл бы null сменой
    changes = {field: value for field, value in body.model_dump(exclude_unset=True).items()
               if value is not None or field in ("category", "description")}
    if "date" in changes:
        changes["date"] = datetime.combine(changes["date"], datetime.min.time())
    try:
        tx = await call_debt_service(debt_service.edit_operation, db, user_id=user_id, transaction_id=tx_id,
                                     **changes)
    except debt_service.NotLinkedError:
        tx = await TransactionRepository(db).update(tx_id, user_id, **changes)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {
        "id": tx.id,
        "type": tx.type,
        "amount": float(tx.amount),
        "currency": tx.currency,
        "category": tx.category,
        "description": tx.description,
        "date": tx.date.isoformat(),
    }


@router.get("/summary")
async def monthly_summary(
    year: int = Query(default=now_tashkent().year),
    month: int = Query(default=now_tashkent().month),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = TransactionRepository(db)
    summary = await repo.get_monthly_summary(user_id, year, month)
    categories = await repo.get_category_stats(user_id, year, month)
    return {"summary": summary, "categories": categories}


@router.delete("/{tx_id}")
async def delete_transaction(
    tx_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    linked = select(DebtLink.id).join(TxModel, TxModel.id == DebtLink.transaction_id).where(
        DebtLink.transaction_id == tx_id, TxModel.user_id == user_id, TxModel.is_active.is_(True)).limit(1)
    if await db.scalar(linked):
        # действующая операция пользователя со связями — через сервис: долги пересчитываются (F19); остальное,
        # и чужой или снятый номер, — как раньше {"deleted": false} (договор API, 4.4)
        await call_debt_service(debt_service.delete_operation, db, user_id=user_id, transaction_id=tx_id)
        return {"deleted": True}
    repo = TransactionRepository(db)
    deleted = await repo.delete(tx_id, user_id)
    return {"deleted": deleted}
