"""Долги — «одна правда» (F1, F5, F13): долг — строка debts, его выдача и возвраты — операции,
связанные с ним в debt_links. Всё одного действия пишется одной транзакцией базы с одним commit.

Правила — docs/ARCHITECTURE.md, раздел 3, «Правила «одной правды»». Методы db/repositories/
сами делают commit, поэтому сервис пишет своими запросами в одной сессии.
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional, get_args

from sqlalchemy.ext.asyncio import AsyncSession

from core.utils.tz import now_tashkent
from db.models import Debt, DebtLink, DebtLinkRole, DebtStatus, Transaction

Currency = Literal["UZS", "USD", "RUB"]
CURRENCIES: tuple[str, ...] = get_args(Currency)  # единственный список кодов валют долгов (F5)
Direction = Literal["they_owe", "i_owe"]
DIRECTIONS: tuple[str, ...] = get_args(Direction)

MAX_NAME_LENGTH = 200  # debts.person_name — String(200)
_AMOUNT_LIMIT = Decimal(10) ** 13  # Numeric(15, 2): до 13 цифр до точки
_CENT = Decimal("0.01")

# Тип, источник и категория операции — как у Mini App (_ACTION_MAP в api/routers/debts.py)
_OPERATIONS = {
    (DebtLinkRole.ISSUE, "they_owe"): ("expense", "debt_given", "Долг выдан"),
    (DebtLinkRole.ISSUE, "i_owe"): ("income", "debt_taken", "Долг получен"),
    (DebtLinkRole.REPAYMENT, "they_owe"): ("income", "debt_returned", "Долг возвращён"),
    (DebtLinkRole.REPAYMENT, "i_owe"): ("expense", "debt_paid", "Долг погашен"),
}


class DebtServiceError(ValueError):
    """Отказ сервиса: неверный ввод или возврат больше остатка. В базе ничего не изменилось."""


def _amount(value) -> Decimal:
    """Сумма — Decimal, int или строка: больше 0, до 13 цифр до точки и до двух после."""
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        raise DebtServiceError("Сумма — число Decimal, int или строка, не float")
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise DebtServiceError("Сумма — число") from None
    if (not amount.is_finite() or amount <= 0 or amount >= _AMOUNT_LIMIT
            or amount != amount.quantize(_CENT)):
        raise DebtServiceError("Сумма — больше 0, до 13 цифр до точки и до двух после")
    return amount.quantize(_CENT)


def _checked_amount(direction, person_name, amount, currency) -> Decimal:
    """Проверяет ввод до первого запроса к базе; возвращает сумму как Decimal с двумя знаками."""
    if currency not in CURRENCIES:
        raise DebtServiceError(f"Валюта — одна из {', '.join(CURRENCIES)}")
    if direction not in DIRECTIONS:
        raise DebtServiceError("Направление — they_owe (мне должны) или i_owe (я должен)")
    if not isinstance(person_name, str) or not person_name.strip() or len(person_name) > MAX_NAME_LENGTH:
        raise DebtServiceError(f"Имя человека — непустое, до {MAX_NAME_LENGTH} символов")
    return _amount(amount)


def _operation(role: DebtLinkRole, *, user_id: int, direction: str, person_name: str,
               amount: Decimal, currency: str, description: Optional[str]) -> Transaction:
    tx_type, source, category = _OPERATIONS[(role, direction)]
    return Transaction(user_id=user_id, type=tx_type, amount=amount, currency=currency, category=category,
                       description=description, source=source, person_name=person_name, date=now_tashkent())


async def issue_debt(session: AsyncSession, *, user_id: int, direction: str, person_name: str, amount,
                     currency: str, due_date: Optional[datetime] = None,
                     description: Optional[str] = None) -> Debt:
    """Дать (they_owe) или взять (i_owe) в долг: новый документ долга, операция и связь issue на всю сумму."""
    amount = _checked_amount(direction, person_name, amount, currency)
    try:
        debt = Debt(user_id=user_id, direction=direction, person_name=person_name, amount=amount,
                    paid_amount=Decimal(0), currency=currency, due_date=due_date, description=description,
                    status=DebtStatus.ACTIVE.value)
        session.add(debt)
        await session.flush()
        operation = _operation(DebtLinkRole.ISSUE, user_id=user_id, direction=direction, person_name=person_name,
                               amount=amount, currency=currency, description=description)
        session.add(operation)
        await session.flush()
        session.add(DebtLink(debt_id=debt.id, transaction_id=operation.id, role=DebtLinkRole.ISSUE.value,
                             amount=amount))
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return debt
