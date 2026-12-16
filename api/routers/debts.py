from datetime import datetime
from typing import Optional

from core.utils.tz import now_tashkent

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from db.models.debt import Debt
from db.models.transaction import Transaction as TxModel
from db.repositories.debt_repo import DebtRepository
from db.repositories.transaction_repo import TransactionRepository

router = APIRouter()

AUTO_SOURCES = ("debt_given", "debt_taken", "debt_returned", "debt_paid")


_MAX_AMOUNT = 1_000_000_000
_ALLOWED_DIRECTIONS = {"i_owe", "they_owe"}
_ALLOWED_ACTIONS = {"give", "take", "receive_return", "my_return"}


class PersonCreate(BaseModel):
    person_name: str = Field(..., min_length=1, max_length=200)


class DebtCreate(BaseModel):
    direction: str
    person_name: str = Field(..., min_length=1, max_length=200)
    amount: float = Field(..., gt=0, le=_MAX_AMOUNT)
    currency: str = Field("UZS", max_length=10)
    description: str | None = Field(None, max_length=500)
    due_date: str | None = None

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, v: str) -> str:
        if v not in _ALLOWED_DIRECTIONS:
            raise ValueError(f"direction must be one of {_ALLOWED_DIRECTIONS}")
        return v


class DebtPayBody(BaseModel):
    amount: float | None = Field(None, gt=0, le=_MAX_AMOUNT)
    person_name: str | None = Field(None, max_length=200)


def _fmt(d) -> dict:
    return {
        "id": d.id,
        "direction": d.direction,
        "person_name": d.person_name,
        "amount": float(d.amount),
        "paid_amount": float(d.paid_amount),
        "currency": d.currency,
        "due_date": d.due_date.isoformat() if d.due_date else None,
        "status": d.status,
        "description": d.description,
    }


@router.post("/persons")
async def create_person(
    body: PersonCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Создаёт человека с нулевым балансом (якорная запись)."""
    repo = DebtRepository(db)
    # Проверяем, нет ли уже этого человека
    existing = await repo.get_by_person(user_id, body.person_name.strip())
    if existing:
        return {"person_name": body.person_name.strip(), "created": False}
    # Создаём закрытую якорную запись с amount=0
    await repo.create(
        user_id=user_id,
        direction="they_owe",
        person_name=body.person_name.strip(),
        amount=0,
        currency="UZS",
        status="closed",
    )
    return {"person_name": body.person_name.strip(), "created": True}


@router.get("/persons")
async def list_persons(
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    # Уникальные имена из якорных debt-записей (включая только что созданных без транзакций)
    debt_names_res = await db.execute(
        select(Debt.person_name)
        .where(Debt.user_id == user_id, Debt.is_active == True)
        .distinct()
    )
    person_names: set[str] = {row[0] for row in debt_names_res}

    # Агрегат по транзакциям: сумма по person_name / source / currency
    tx_res = await db.execute(
        select(
            TxModel.person_name,
            TxModel.source,
            TxModel.currency,
            func.sum(TxModel.amount).label("total"),
            func.count().label("cnt"),
        )
        .where(
            TxModel.user_id == user_id,
            TxModel.is_active == True,
            TxModel.source.in_(AUTO_SOURCES),
            TxModel.person_name.isnot(None),
        )
        .group_by(TxModel.person_name, TxModel.source, TxModel.currency)
    )

    # Дата последней транзакции — для сортировки списка
    latest_res = await db.execute(
        select(
            TxModel.person_name,
            func.max(TxModel.date).label("latest"),
        )
        .where(
            TxModel.user_id == user_id,
            TxModel.is_active == True,
            TxModel.source.in_(AUTO_SOURCES),
            TxModel.person_name.isnot(None),
        )
        .group_by(TxModel.person_name)
    )
    latest_dates = {row.person_name: row.latest for row in latest_res}

    persons: dict[str, dict] = {
        n: {"person_name": n, "they_owe": {}, "i_owe": {}, "total_count": 0, "active_count": 0}
        for n in person_names
    }
    for row in tx_res:
        n, src, cur, tot, cnt = row.person_name, row.source, row.currency, float(row.total), int(row.cnt)
        if n not in persons:
            persons[n] = {"person_name": n, "they_owe": {}, "i_owe": {}, "total_count": 0, "active_count": 0}
        persons[n]["total_count"] += cnt
        if src == "debt_given":
            persons[n]["they_owe"][cur] = persons[n]["they_owe"].get(cur, 0) + tot
        elif src == "debt_returned":
            persons[n]["they_owe"][cur] = persons[n]["they_owe"].get(cur, 0) - tot
        elif src == "debt_taken":
            persons[n]["i_owe"][cur] = persons[n]["i_owe"].get(cur, 0) + tot
        elif src == "debt_paid":
            persons[n]["i_owe"][cur] = persons[n]["i_owe"].get(cur, 0) - tot

    result = []
    for p in persons.values():
        for cur in list(p["they_owe"]):
            if p["they_owe"][cur] <= 0:
                del p["they_owe"][cur]
        for cur in list(p["i_owe"]):
            if p["i_owe"][cur] <= 0:
                del p["i_owe"][cur]
        p["active_count"] = int(bool(p["they_owe"] or p["i_owe"]))
        result.append(p)

    # Сортировка: по дате последней транзакции (новые вверх), без транзакций — в конец
    result.sort(key=lambda p: latest_dates.get(p["person_name"]) or datetime.min, reverse=True)
    return result


@router.get("/persons/{person_name}")
async def get_person_detail(
    person_name: str,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    debt_repo = DebtRepository(db)
    tx_repo = TransactionRepository(db)
    debts = await debt_repo.get_by_person(user_id, person_name)
    transactions = await tx_repo.get_by_person(user_id, person_name)
    return {
        "person_name": person_name,
        "debts": [_fmt(d) for d in debts],
        "transactions": [
            {
                "id": t.id,
                "type": t.type,
                "amount": float(t.amount),
                "currency": t.currency,
                "category": t.category,
                "description": t.description,
                "source": t.source,
                "date": t.date.isoformat(),
            }
            for t in transactions
        ],
    }


class DebtTxCreate(BaseModel):
    person_name: str = Field(..., min_length=1, max_length=200)
    action: str
    amount: float = Field(..., gt=0, le=_MAX_AMOUNT)
    currency: str = Field("UZS", max_length=10)
    description: str | None = Field(None, max_length=500)
    date: str | None = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        if v not in _ALLOWED_ACTIONS:
            raise ValueError(f"action must be one of {_ALLOWED_ACTIONS}")
        return v


_ACTION_MAP = {
    "give":           ("expense", "debt_given",    "Долг выдан"),
    "take":           ("income",  "debt_taken",    "Долг получен"),
    "receive_return": ("income",  "debt_returned", "Долг возвращён"),
    "my_return":      ("expense", "debt_paid",     "Долг погашен"),
}


@router.post("/add_tx")
async def add_debt_tx(
    body: DebtTxCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Создаёт одну транзакцию для долговой операции. Баланс считается из транзакций на фронте."""
    if body.action not in _ACTION_MAP:
        raise HTTPException(status_code=400, detail="Unknown action")
    tx_type, source, category = _ACTION_MAP[body.action]
    try:
        dt = datetime.fromisoformat(body.date) if body.date else now_tashkent()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO 8601.")
    tx_repo = TransactionRepository(db)
    tx = await tx_repo.create(
        user_id=user_id,
        type=tx_type,
        amount=body.amount,
        currency=body.currency,
        category=category,
        description=body.description,
        source=source,
        person_name=body.person_name,
        date=dt,
    )
    return {"id": tx.id}


@router.get("/")
async def list_debts(
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = DebtRepository(db)
    debts = await repo.get_all(user_id, status)
    return [_fmt(d) for d in debts]


@router.post("/")
async def create_debt(
    body: DebtCreate,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = DebtRepository(db)
    due = None
    if body.due_date:
        try:
            due = datetime.fromisoformat(body.due_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid due_date format. Use ISO 8601.")
    debt = await repo.create(
        user_id=user_id,
        direction=body.direction,
        person_name=body.person_name,
        amount=body.amount,
        currency=body.currency,
        description=body.description,
        due_date=due,
    )

    # Создаём транзакцию при выдаче/получении долга
    tx_repo = TransactionRepository(db)
    if body.direction == "they_owe":
        await tx_repo.create(
            user_id=user_id,
            type="expense",
            amount=body.amount,
            currency=body.currency,
            category="Долг выдан",
            description=body.description,
            source="debt_given",
            person_name=body.person_name,
            date=now_tashkent(),
        )
    else:
        await tx_repo.create(
            user_id=user_id,
            type="income",
            amount=body.amount,
            currency=body.currency,
            category="Долг получен",
            description=body.description,
            source="debt_taken",
            person_name=body.person_name,
            date=now_tashkent(),
        )

    return _fmt(debt)


@router.post("/{debt_id}/pay")
async def pay_debt(
    debt_id: int,
    body: DebtPayBody,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = DebtRepository(db)
    debt = await repo.get_by_id(debt_id, user_id)
    if not debt:
        raise HTTPException(status_code=404, detail="Долг не найден")

    remaining = float(debt.amount) - float(debt.paid_amount)
    pay_amount = body.amount if body.amount is not None else remaining
    # person_name: явное значение из запроса > из записи долга
    tx_person_name = body.person_name or debt.person_name

    updated = await repo.mark_returned(debt_id, user_id, body.amount)

    # Создаём транзакцию при погашении
    tx_repo = TransactionRepository(db)
    if debt.direction == "they_owe":
        await tx_repo.create(
            user_id=user_id,
            type="income",
            amount=pay_amount,
            currency=debt.currency,
            category="Долг возвращён",
            description=None,
            source="debt_returned",
            person_name=tx_person_name,
            date=now_tashkent(),
        )
    else:
        await tx_repo.create(
            user_id=user_id,
            type="expense",
            amount=pay_amount,
            currency=debt.currency,
            category="Долг погашен",
            description=None,
            source="debt_paid",
            person_name=tx_person_name,
            date=now_tashkent(),
        )

    return _fmt(updated)


@router.delete("/{debt_id}")
async def delete_debt(
    debt_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    repo = DebtRepository(db)
    deleted = await repo.delete(debt_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Долг не найден")
    return {"deleted": True}


@router.delete("/persons/{person_name}")
async def delete_person(
    person_name: str,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Удаляет человека только если нет транзакций и нет долговых операций."""
    tx_repo = TransactionRepository(db)
    txs = await tx_repo.get_by_person(user_id, person_name)
    debt_repo = DebtRepository(db)
    debts = await debt_repo.get_by_person(user_id, person_name)
    # non-anchor debts: записи с amount > 0 (реальные операции, не якорные)
    non_anchor = [d for d in debts if float(d.amount) > 0]
    if txs or non_anchor:
        raise HTTPException(status_code=400, detail="Нельзя удалить: есть история транзакций")
    for d in debts:
        d.is_active = False
    await db.commit()
    return {"deleted": True}
