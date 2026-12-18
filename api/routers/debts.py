from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, NaiveDatetime, StringConstraints, field_validator, model_validator
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_owner_id
from core.services import debts as service
from core.services.debts import Currency, Direction, DebtServiceError
from db.models import DebtLink
from db.models.debt import Debt
from db.models.transaction import Transaction as TxModel
from db.repositories.debt_repo import DebtRepository
from db.repositories.transaction_repo import TransactionRepository

router = APIRouter()

AUTO_SOURCES = ("debt_given", "debt_taken", "debt_returned", "debt_paid")


_MAX_AMOUNT = 1_000_000_000
_ALLOWED_DIRECTIONS = {"i_owe", "they_owe"}
_ALLOWED_ACTIONS = {"give", "take", "receive_return", "my_return"}
_ISSUES = {"give": "they_owe", "take": "i_owe"}  # действие add_tx → направление долга
_RETURNS = {"receive_return": "they_owe", "my_return": "i_owe"}

# Суммы — Decimal до двух знаков: float на пути в базу теряет копейки (договор API, раздел «Долги»)
Amount = Annotated[Decimal, Field(gt=0, le=_MAX_AMOUNT, decimal_places=2)]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


async def _service(call, db: AsyncSession, **params):
    """Запись через сервис долгов; его отказ — 409 с его текстом. Различие 404 и 409 по типу отказа — после
    подклассов DebtServiceError в сервисе."""
    try:
        return await call(db, **params)
    except DebtServiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


class PersonCreate(BaseModel):
    person_name: str = Field(..., min_length=1, max_length=200)


class DebtCreate(BaseModel):
    direction: str
    person_name: PersonName
    amount: Amount
    currency: Currency = "UZS"
    description: str | None = Field(None, max_length=500)
    due_date: date | None = None

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, v: str) -> str:
        if v not in _ALLOWED_DIRECTIONS:
            raise ValueError(f"direction must be one of {_ALLOWED_DIRECTIONS}")
        return v


class DebtPayBody(BaseModel):
    amount: Amount | None = None
    person_name: str | None = Field(None, max_length=200)  # не читается: возврат пишется на человека этого долга


class PersonClose(BaseModel):
    direction: Direction
    currency: str = Field(max_length=3)  # как у возврата: и по старому долгу с кодом не из списка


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
    person_name: PersonName
    action: str
    amount: Amount
    currency: str = Field("UZS", max_length=3)  # возврат — и по старому долгу с кодом не из списка
    description: str | None = Field(None, max_length=500)
    date: NaiveDatetime | None = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        if v not in _ALLOWED_ACTIONS:
            raise ValueError(f"action must be one of {_ALLOWED_ACTIONS}")
        return v

    @model_validator(mode="after")
    def issue_currency(self):
        if self.action in _ISSUES and self.currency not in service.CURRENCIES:
            raise ValueError(f"currency of a new debt must be one of {service.CURRENCIES}")
        return self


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
    """Долговая операция экрана «Долги» через сервис: выдача — новый долг, возврат — по самым старым долгам
    человека в этой валюте и направлении. Ответ — номер операции."""
    params = dict(user_id=user_id, person_name=body.person_name, amount=body.amount, currency=body.currency,
                  description=body.description)
    if body.action in _ISSUES:
        debt = await _service(service.issue_debt, db, direction=_ISSUES[body.action], **params)
        tx_id = await db.scalar(select(DebtLink.transaction_id).where(DebtLink.debt_id == debt.id))
    else:
        tx_id = (await _service(service.repay_debts, db, direction=_RETURNS[body.action], **params)).id
    if body.date is not None:
        # shortcut: у сервиса нет параметра даты — дата ставится второй записью; добавят в сервис — передавать туда
        await _service(service.edit_operation, db, user_id=user_id, transaction_id=tx_id, date=body.date)
    return {"id": tx_id}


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
    due = datetime.combine(body.due_date, time()) if body.due_date else None
    debt = await _service(service.issue_debt, db, user_id=user_id, direction=body.direction,
                          person_name=body.person_name, amount=body.amount, currency=body.currency,
                          due_date=due, description=body.description)
    return _fmt(debt)


@router.post("/{debt_id}/pay")
async def pay_debt(
    debt_id: int,
    body: DebtPayBody,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Без суммы — «Закрыть» этот долг; с суммой — возврат по человеку, направлению и валюте этого долга:
    гасятся самые старые долги человека, не обязательно этот."""
    debt = await DebtRepository(db).get_by_id(debt_id, user_id)
    if not debt:
        raise HTTPException(status_code=404, detail="Долг не найден")
    if body.amount is None:
        await _service(service.close_debt, db, user_id=user_id, debt_id=debt_id)
    else:
        await _service(service.repay_debts, db, user_id=user_id, direction=debt.direction,
                       person_name=debt.person_name, amount=body.amount, currency=debt.currency)
    await db.refresh(debt)
    return _fmt(debt)


@router.delete("/{debt_id}")
async def delete_debt(
    debt_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    if not await DebtRepository(db).get_by_id(debt_id, user_id):
        raise HTTPException(status_code=404, detail="Долг не найден")
    await _service(service.delete_debt, db, user_id=user_id, debt_id=debt_id)
    return {"deleted": True}


@router.delete("/persons/{person_name}")
async def delete_person(
    person_name: str,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """Удаляет человека только если нет транзакций и нет долговых операций."""
    await _service(service.delete_person, db, user_id=user_id, person_name=person_name)
    return {"deleted": True}


@router.post("/persons/{person_name}/close")
async def close_person(
    person_name: str,
    body: PersonClose,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_owner_id),
):
    """«Закрыть» весь остаток человека в этой валюте и направлении: одна операция возврата."""
    operation = await _service(service.close_person_debts, db, user_id=user_id, person_name=person_name,
                               direction=body.direction, currency=body.currency)
    return {"id": operation.id, "amount": float(operation.amount), "currency": operation.currency}
