"""Долги — «одна правда» (F1, F5, F13, F17, F19): долг — строка debts, его выдача и возвраты — операции,
связанные с ним в debt_links. Всё одного действия пишется одной транзакцией базы с одним commit.

Правила — docs/ARCHITECTURE.md, раздел 3, «Правила «одной правды»». Методы db/repositories/
сами делают commit, поэтому сервис пишет своими запросами в одной сессии.
"""
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional, get_args

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.utils.tz import now_tashkent
from db.models import Debt, DebtLink, DebtLinkRole, DebtStatus, Transaction
from db.repositories.transaction_repo import TransactionRepository

logger = logging.getLogger(__name__)

Currency = Literal["UZS", "USD", "RUB"]
CURRENCIES: tuple[str, ...] = get_args(Currency)  # единственный список кодов валют долгов (F5)
Direction = Literal["they_owe", "i_owe"]
DIRECTIONS: tuple[str, ...] = get_args(Direction)

MAX_NAME_LENGTH = 200  # debts.person_name — String(200)
_AMOUNT_LIMIT = Decimal(10) ** 13  # Numeric(15, 2): до 13 цифр до точки
_CENT = Decimal("0.01")
_OPEN = (DebtStatus.ACTIVE.value, DebtStatus.PARTIAL.value)  # открытые долги — с остатком
_EDITABLE = frozenset({"type", "amount", "currency", "category", "description", "date"})  # PUT /api/transactions/{id}
_CURRENCY_REFUSAL = f"Валюта — одна из {', '.join(CURRENCIES)}"
_CODE_LENGTH = 3  # debts.currency — String(3)
_OLD_DEBT_REFUSAL = "Этот долг пока нельзя изменить: по нему есть записи старой версии"
_NOTHING_TO_REPAY = {"they_owe": "Возвращать нечего: вам не должны в {currency}",
                     "i_owe": "Возвращать нечего: вы не должны в {currency}"}

# Тип, источник и категория операции — как у Mini App (_ACTION_MAP в api/routers/debts.py)
_OPERATIONS = {
    (DebtLinkRole.ISSUE, "they_owe"): ("expense", "debt_given", "Долг выдан"),
    (DebtLinkRole.ISSUE, "i_owe"): ("income", "debt_taken", "Долг получен"),
    (DebtLinkRole.REPAYMENT, "they_owe"): ("income", "debt_returned", "Долг возвращён"),
    (DebtLinkRole.REPAYMENT, "i_owe"): ("expense", "debt_paid", "Долг погашен"),
}


class DebtServiceError(ValueError):
    """Отказ сервиса: неверный ввод, запись не найдена или действие нарушило бы правило. В базе ничего не изменилось."""


class NotFoundError(DebtServiceError):
    """Долг или операция пользователя не найдены, или операция уже снята (в API — 404)."""


class NotLinkedError(DebtServiceError):
    """Операция не связана с долгом: её правит маршрут без сервиса, как раньше."""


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


def _check_person(direction, person_name, currency, *, any_code: bool = False) -> None:
    """Проверяет ввод человека до первого запроса к базе: валюта, направление, имя. Валюта — из списка; с any_code —
    любой код до трёх печатных знаков, не пустой и не из пробелов: его сверят с открытыми долгами человека
    (_open_debts, вопрос 41)."""
    if (not isinstance(currency, str) or not currency.strip() or len(currency) > _CODE_LENGTH
            or not currency.isprintable() or (currency not in CURRENCIES and not any_code)):
        raise DebtServiceError(_CURRENCY_REFUSAL)
    if direction not in DIRECTIONS:
        raise DebtServiceError("Направление — they_owe (мне должны) или i_owe (я должен)")
    if not isinstance(person_name, str) or not person_name.strip() or len(person_name) > MAX_NAME_LENGTH:
        raise DebtServiceError(f"Имя человека — непустое, до {MAX_NAME_LENGTH} символов")


def _checked_amount(direction, person_name, amount, currency, *, any_code: bool = False) -> Decimal:
    """Проверяет ввод до первого запроса к базе; возвращает сумму как Decimal с двумя знаками."""
    _check_person(direction, person_name, currency, any_code=any_code)
    return _amount(amount)


def _status(amount: Decimal, repaid: Decimal) -> str:
    """active — ничего не возвращено, partial — часть, closed — всё."""
    if repaid <= 0:
        return DebtStatus.ACTIVE.value
    return DebtStatus.CLOSED.value if repaid >= amount else DebtStatus.PARTIAL.value


def _person(user_id: int, direction: str, person_name: str, currency: str) -> tuple:
    """Условия выборки: не удалённые долги человека у этого пользователя в этой валюте и направлении."""
    return (Debt.user_id == user_id, Debt.direction == direction, Debt.person_name == person_name,
            Debt.currency == currency, Debt.is_active.is_(True))


@asynccontextmanager
async def _one_transaction(session: AsyncSession):
    """Всё действие — одна транзакция базы: commit в конце, при любой ошибке — rollback, в базе ничего не меняется."""
    try:
        yield
        await session.commit()
    except Exception:
        await session.rollback()
        raise


async def _locked_debts(session: AsyncSession, *conditions) -> list[Debt]:
    """Долги в порядке погашения — по дате записи, при равной дате по номеру, — заблокированные до конца
    транзакции (SELECT … FOR UPDATE): одновременное действие ждёт и потом видит новый остаток. Все действия
    блокируют долги в этом порядке, после своей операции, поэтому не ждут друг друга по кругу."""
    return list((await session.scalars(
        select(Debt).where(*conditions).order_by(Debt.created_at, Debt.id)
        .with_for_update().execution_options(populate_existing=True))).all())


async def _open_debts(session: AsyncSession, user_id: int, direction: str, person_name: str,
                      currency: str) -> list[Debt]:
    """Открытые долги человека в этой валюте и направлении, заблокированные в порядке погашения. Код валюты не из
    списка принимается, только если такие долги есть: старый долг гасится в своей валюте (вопрос 41)."""
    debts = await _locked_debts(session, *_person(user_id, direction, person_name, currency), Debt.status.in_(_OPEN))
    if currency not in CURRENCIES and not debts:
        raise DebtServiceError(_CURRENCY_REFUSAL)
    return debts


async def _repaid(session: AsyncSession, debt_ids: list[int]) -> dict[int, Decimal]:
    """Сколько возвращено по каждому долгу: связи repayment у активных операций и связи legacy."""
    rows = await session.execute(
        select(DebtLink.debt_id, func.sum(DebtLink.amount))
        .outerjoin(Transaction, Transaction.id == DebtLink.transaction_id)
        .where(DebtLink.debt_id.in_(debt_ids),
               or_(DebtLink.role == DebtLinkRole.LEGACY.value,
                   and_(DebtLink.role == DebtLinkRole.REPAYMENT.value, Transaction.is_active.is_(True))))
        .group_by(DebtLink.debt_id))
    return {**dict.fromkeys(debt_ids, Decimal(0)), **dict(rows.tuples().all())}


async def _checked_repaid(session: AsyncSession, debts: list[Debt]) -> dict[int, Decimal]:
    """Сколько возвращено по каждому долгу по связям, если paid_amount в строке с этим совпадает. У старого долга
    до переноса (этап 1б) или погашенного старым каналом мимо связей не совпадает: остаток по связям завысил бы
    долг, а пересчёт стёр бы погашенное — отказ. Текст отказа доходит до человека в боте и Mini App, поэтому номер
    долга и суммы — только в журнал, без имени."""
    repaid = await _repaid(session, [debt.id for debt in debts])
    for debt in debts:
        if debt.paid_amount != repaid[debt.id]:
            logger.warning("Долг %s не изменён: погашено %s, по связям %s — сначала перенос старых записей (этап 1б)",
                           debt.id, debt.paid_amount, repaid[debt.id])
            raise DebtServiceError(_OLD_DEBT_REFUSAL)
    return repaid


async def _paid(session: AsyncSession, debt: Debt) -> Decimal:
    """Погашено по долгу — большее из суммы по связям и paid_amount в строке: у старого долга до переноса связей нет."""
    return max((await _repaid(session, [debt.id]))[debt.id], debt.paid_amount)


async def _refresh(session: AsyncSession, debts) -> None:
    """Пересчитывает paid_amount и статус долгов по их связям — правило «одной правды»."""
    await session.flush()
    repaid = await _repaid(session, [debt.id for debt in debts])
    for debt in debts:
        debt.paid_amount = repaid[debt.id]
        debt.status = _status(debt.amount, repaid[debt.id])


def _operation(role: DebtLinkRole, *, user_id: int, direction: str, person_name: str, amount: Decimal,
               currency: str, description: Optional[str], date: Optional[datetime] = None) -> Transaction:
    """Операция выдачи или возврата; дата — данная (задним числом) или сейчас по Ташкенту."""
    tx_type, source, category = _OPERATIONS[(role, direction)]
    return Transaction(user_id=user_id, type=tx_type, amount=amount, currency=currency, category=category,
                       description=description, source=source, person_name=person_name,
                       date=date if date is not None else now_tashkent())


def _allocate(debts: list[Debt], repaid: dict[int, Decimal], amount: Decimal,
              currency: str) -> list[tuple[Debt, Decimal]]:
    """Раскладывает возврат по долгам в порядке погашения, каждому не больше остатка (F13); больше общего остатка —
    отказ (вопрос 28, подтверждено владельцем 17.12)."""
    parts, left = [], amount
    for debt in debts:
        part = min(left, debt.amount - repaid[debt.id])
        if part > 0:
            parts.append((debt, part))
            left -= part
    if left > 0:
        raise DebtServiceError(f"Возврат больше остатка: осталось {amount - left} {currency}")
    return parts


async def _write_repayment(session: AsyncSession, operation: Transaction, parts, old_debts=()) -> Transaction:
    """Пишет операцию возврата и её связи с долгами (parts — пары «долг, сумма») и пересчитывает эти долги
    и old_debts — долги прежних связей операции."""
    session.add(operation)
    await session.flush()
    session.add_all([DebtLink(debt_id=debt.id, transaction_id=operation.id, role=DebtLinkRole.REPAYMENT.value,
                              amount=part) for debt, part in parts])
    await _refresh(session, {*old_debts, *(debt for debt, _ in parts)})
    return operation


async def issue_debt(session: AsyncSession, *, user_id: int, direction: str, person_name: str, amount,
                     currency: str, due_date: Optional[datetime] = None, description: Optional[str] = None,
                     date: Optional[datetime] = None) -> Debt:
    """Дать (they_owe) или взять (i_owe) в долг: новый документ долга, операция и связь issue на всю сумму.
    date — дата операции (запись задним числом); без неё — сейчас по Ташкенту."""
    amount = _checked_amount(direction, person_name, amount, currency)
    async with _one_transaction(session):
        debt = Debt(user_id=user_id, direction=direction, person_name=person_name, amount=amount,
                    paid_amount=Decimal(0), currency=currency, due_date=due_date, description=description,
                    status=DebtStatus.ACTIVE.value)
        session.add(debt)
        await session.flush()
        operation = _operation(DebtLinkRole.ISSUE, user_id=user_id, direction=direction, person_name=person_name,
                               amount=amount, currency=currency, description=description, date=date)
        session.add(operation)
        await session.flush()
        session.add(DebtLink(debt_id=debt.id, transaction_id=operation.id, role=DebtLinkRole.ISSUE.value,
                             amount=amount))
    return debt


async def repay_debts(session: AsyncSession, *, user_id: int, direction: str, person_name: str, amount,
                      currency: str, description: Optional[str] = None,
                      date: Optional[datetime] = None) -> Transaction:
    """Возврат части: одна операция, разложенная по открытым долгам человека в этой валюте и направлении.

    Сначала самые старые по дате записи, при равной дате — по номеру (F13; вопрос 24, подтверждено владельцем 17.12),
    каждому долгу не больше остатка. Больше общего остатка — отказ (вопрос 28, подтверждено владельцем 17.12).
    Человек — точное person_name, как в DebtRepository.get_by_person. Валюта — из списка или код открытого
    старого долга человека в этом направлении (вопрос 41); открытых долгов в ней нет — отказ «Возвращать нечего».
    date — дата операции, как у выдачи.
    """
    amount = _checked_amount(direction, person_name, amount, currency, any_code=True)
    async with _one_transaction(session):
        debts = await _open_debts(session, user_id, direction, person_name, currency)
        if not debts:  # иначе отказ «Возврат больше остатка: осталось 0.00 …»
            raise DebtServiceError(_NOTHING_TO_REPAY[direction].format(currency=currency))
        parts = _allocate(debts, await _checked_repaid(session, debts), amount, currency)
        operation = await _write_repayment(session, _operation(
            DebtLinkRole.REPAYMENT, user_id=user_id, direction=direction, person_name=person_name, amount=amount,
            currency=currency, description=description, date=date), parts)
    return operation


async def close_debt(session: AsyncSession, *, user_id: int, debt_id: int,
                     description: Optional[str] = None) -> Transaction:
    """«Закрыть» один долг по номеру: одна операция возврата на весь его остаток (F13, F17; вариант вопроса 24)."""
    async with _one_transaction(session):
        debts = await _locked_debts(session, Debt.id == debt_id, Debt.user_id == user_id, Debt.is_active.is_(True))
        if not debts:
            raise NotFoundError("Долг не найден")
        operation = await _close(session, debts, description)
    return operation


async def close_person_debts(session: AsyncSession, *, user_id: int, direction: str, person_name: str,
                             currency: str, description: Optional[str] = None) -> Transaction:
    """«Закрыть» весь остаток человека в этой валюте и направлении: одна операция возврата, связанная с каждым
    открытым долгом на его остаток (F13, F17; вариант вопроса 24). Валюта — как у возврата части: код старого
    долга не из списка тоже (вопрос 41; ДОПУЩЕНИЕ записи «Вопрос 41: …», 17.12)."""
    _check_person(direction, person_name, currency, any_code=True)
    async with _one_transaction(session):
        debts = await _open_debts(session, user_id, direction, person_name, currency)
        operation = await _close(session, debts, description)
    return operation


async def _close(session: AsyncSession, debts: list[Debt], description: Optional[str]) -> Transaction:
    """Одна операция возврата на весь остаток долгов, по связи с каждым на его остаток; закрывать нечего — отказ."""
    repaid = await _checked_repaid(session, debts)
    parts = [(debt, debt.amount - repaid[debt.id]) for debt in debts if debt.amount > repaid[debt.id]]
    if not parts:
        raise DebtServiceError("Закрывать нечего: остатка нет")
    debt = parts[0][0]
    return await _write_repayment(session, _operation(
        DebtLinkRole.REPAYMENT, user_id=debt.user_id, direction=debt.direction, person_name=debt.person_name,
        amount=sum(part for _, part in parts), currency=debt.currency, description=description), parts)


async def _locked_operation(session: AsyncSession, user_id: int,
                            transaction_id: int) -> tuple[Transaction, list[DebtLink]]:
    """Действующая операция пользователя и её связи с долгами; операция блокируется раньше своих долгов."""
    operation = await session.scalar(
        select(Transaction).where(Transaction.id == transaction_id, Transaction.user_id == user_id)
        .with_for_update().execution_options(populate_existing=True))
    if operation is None:
        raise NotFoundError("Операция не найдена")
    if not operation.is_active:
        raise NotFoundError("Операция уже снята")
    links = list((await session.scalars(
        select(DebtLink).where(DebtLink.transaction_id == operation.id).order_by(DebtLink.id))).all())
    if not links:
        raise NotLinkedError("Операция не связана с долгом — её правят без сервиса")
    return operation, links


async def _deactivate(session: AsyncSession, operation: Transaction, links: list[DebtLink]) -> None:
    """Снимает возврат: связи остаются, но не считаются; его долги пересчитываются."""
    debts = await _locked_debts(session, Debt.id.in_([link.debt_id for link in links]))
    await _checked_repaid(session, debts)
    operation.is_active = False
    await _refresh(session, debts)


async def cancel_operation(session: AsyncSession, *, user_id: int, transaction_id: int) -> Transaction:
    """«Отменить» возврат или «Закрыть»: операция снимается (is_active = false), её связи остаются, но не
    считаются, а paid_amount и статус её долгов пересчитываются (F17). Срока у сервиса нет — 6 секунд держит
    экран (этап 3). Выдачу не отменяют: её удаляют вместе с долгом."""
    async with _one_transaction(session):
        operation, links = await _locked_operation(session, user_id, transaction_id)
        if any(link.role != DebtLinkRole.REPAYMENT.value for link in links):
            raise DebtServiceError("Отменить можно только возврат — выдачу удаляют вместе с долгом")
        await _deactivate(session, operation, links)
    return operation


async def edit_operation(session: AsyncSession, *, user_id: int, transaction_id: int, **changes) -> Transaction:
    """Правка операции, связанной с долгом (F19), — поля, как у PUT /api/transactions/{id}. Новая сумма возврата
    раскладывается по долгам заново, новая сумма выдачи меняет сумму долга, но не ниже погашенного; смена типа или
    валюты — отказ; дата, описание и категория правятся. Операцию без связей сервис не правит: её правит маршрут."""
    unknown = sorted(set(changes) - _EDITABLE)
    if unknown:
        raise DebtServiceError(f"Эти поля операции не правятся: {', '.join(unknown)}")
    amount = _amount(changes["amount"]) if "amount" in changes else None
    async with _one_transaction(session):
        operation, links = await _locked_operation(session, user_id, transaction_id)
        if any(field in changes and changes[field] != getattr(operation, field) for field in ("type", "currency")):
            raise DebtServiceError("Тип и валюту операции, связанной с долгом, не меняют — удалите её и запишите заново")
        for field in ("category", "description", "date"):
            if field in changes:
                setattr(operation, field, changes[field])
        if amount is not None and amount != operation.amount:
            if links[0].role == DebtLinkRole.ISSUE.value:
                await _change_issue(session, operation, links[0], amount)
            else:
                await _reallocate(session, operation, links, amount)
    return operation


async def _change_issue(session: AsyncSession, operation: Transaction, link: DebtLink, amount: Decimal) -> None:
    """Новая сумма выдачи — новая сумма долга и связи issue, но не ниже погашенного."""
    [debt] = await _locked_debts(session, Debt.id == link.debt_id)
    repaid = (await _checked_repaid(session, [debt]))[debt.id]
    if amount < repaid:
        raise DebtServiceError(f"Сумма выдачи меньше погашенного: погашено {repaid} {debt.currency}")
    operation.amount = link.amount = debt.amount = amount
    await _refresh(session, [debt])


async def _reallocate(session: AsyncSession, operation: Transaction, links: list[DebtLink], amount: Decimal) -> None:
    """Новая сумма возврата раскладывается заново по F13 — по всем не удалённым долгам человека в этой валюте
    и направлении, в том числе закрытым этой операцией; остаток — без неё. Человек, валюта и направление — по
    долгам её связей: у возвратов бота после переноса person_name пуст. Долг её связей, скрытый старым маршрутом
    DELETE /api/debts/{id}, блокируется и пересчитывается без её связи, но в раскладку не входит."""
    linked = (await session.scalars(select(Debt).where(Debt.id.in_([link.debt_id for link in links])))).all()
    people = {(debt.user_id, debt.direction, debt.person_name, debt.currency) for debt in linked}
    if len(people) != 1:
        raise DebtServiceError("Связи операции ведут к долгам разных людей или валют — сумму не поправить")
    debts = await _locked_debts(session, or_(and_(*_person(*people.pop())), Debt.id.in_([d.id for d in linked])))
    await _checked_repaid(session, debts)
    for link in links:
        await session.delete(link)
    await session.flush()  # пара «долг — операция» уникальна: старые связи удаляются до записи новых
    debts = [debt for debt in debts if debt.is_active]
    parts = _allocate(debts, await _repaid(session, [debt.id for debt in debts]), amount, operation.currency)
    operation.amount = amount
    await _write_repayment(session, operation, parts, old_debts=linked)


async def delete_operation(session: AsyncSession, *, user_id: int, transaction_id: int) -> Transaction:
    """Удаление операции, связанной с долгом (F19): возврат — как «Отменить»; выдача скрывает и себя, и долг."""
    async with _one_transaction(session):
        operation, links = await _locked_operation(session, user_id, transaction_id)
        if links[0].role == DebtLinkRole.ISSUE.value:
            [debt] = await _locked_debts(session, Debt.id == links[0].debt_id)
            await _hide(session, debt, operation)
        else:
            await _deactivate(session, operation, links)
    return operation


async def delete_debt(session: AsyncSession, *, user_id: int, debt_id: int) -> Debt:
    """DELETE /api/debts/{id} — как удаление его выдачи (F19). У старого долга без связи issue — то же правило
    (вопрос 40, подтверждено владельцем 17.12)."""
    async with _one_transaction(session):
        issue = (await session.scalars(  # операция блокируется раньше долга
            select(Transaction).join(DebtLink, DebtLink.transaction_id == Transaction.id)
            .where(DebtLink.debt_id == debt_id, DebtLink.role == DebtLinkRole.ISSUE.value,
                   Transaction.user_id == user_id, Transaction.is_active.is_(True))
            .with_for_update(of=Transaction).execution_options(populate_existing=True))).first()
        debts = await _locked_debts(session, Debt.id == debt_id, Debt.user_id == user_id, Debt.is_active.is_(True))
        if not debts:
            raise NotFoundError("Долг не найден")
        await _hide(session, debts[0], issue)
    return debts[0]


async def _hide(session: AsyncSession, debt: Debt, issue: Optional[Transaction]) -> None:
    """Скрывает долг и его выдачу (is_active = false), если по долгу ничего не погашено — ни по связям, ни в строке."""
    paid = await _paid(session, debt)
    if paid > 0:
        raise DebtServiceError(f"По долгу уже погашено {paid} {debt.currency} — сначала удалите возвраты")
    debt.is_active = False
    if issue is not None:
        issue.is_active = False


async def delete_person(session: AsyncSession, *, user_id: int, person_name: str) -> int:
    """Удаление человека — проверка delete_person из api/routers/debts.py как есть: есть его операции с источником
    долга или долг больше 0 — отказ, иначе его пустые записи скрываются (is_active = false). Возвращает их число."""
    async with _one_transaction(session):
        debts = await _locked_debts(session, Debt.user_id == user_id, Debt.person_name == person_name,
                                    Debt.is_active.is_(True))
        operation_id = await session.scalar(
            select(Transaction.id).where(Transaction.user_id == user_id, Transaction.is_active.is_(True),
                                         Transaction.source.in_(TransactionRepository.AUTO_SOURCES),
                                         Transaction.person_name == person_name).limit(1))
        if operation_id is not None or any(debt.amount > 0 for debt in debts):
            raise DebtServiceError("Человека не удалить: у него есть операции или долги")
        for debt in debts:
            debt.is_active = False
    return len(debts)


async def debt_totals(session: AsyncSession, *, user_id: int,
                      person_name: Optional[str] = None) -> dict[tuple[str, str], Decimal]:
    """Остатки открытых долгов по направлению и валюте: сумма amount − paid_amount долгов с is_active и статусом
    active или partial (F1, F5). Валюты не складываются, встречные долги не зачитываются (вопрос 17), старый код
    валюты не из списка — своей строкой. С person_name — остатки одного человека."""
    query = (select(Debt.direction, Debt.currency, func.sum(Debt.amount - Debt.paid_amount))
             .where(Debt.user_id == user_id, Debt.is_active.is_(True), Debt.status.in_(_OPEN))
             .group_by(Debt.direction, Debt.currency))
    if person_name is not None:
        query = query.where(Debt.person_name == person_name)
    return {(direction, currency): total for direction, currency, total in (await session.execute(query)).tuples()}


@dataclass(frozen=True)
class Person:
    """Человек пользователя для списка и карточки долгов. totals и nearest_due — по паре «направление, валюта»
    его открытых долгов: остаток, как debt_totals(person_name=…), и ближайший срок (None — сроков нет). debts — его
    не скрытые долги, открытые и закрытые, в порядке погашения, без записи человека без долга (вид 4)."""
    name: str
    totals: dict[tuple[str, str], Decimal]
    nearest_due: dict[tuple[str, str], Optional[datetime]]
    debts: tuple[Debt, ...]


async def list_people(session: AsyncSession, *, user_id: int) -> list[Person]:
    """Люди пользователя по имени: имя из не скрытых строк debts или действующих операций долга с person_name,
    как в list_persons (api/routers/debts.py). Человек без долга — с пустыми остатками. Только чтение, без commit."""
    totals: dict[str, dict] = {}
    nearest_due: dict[str, dict] = {}
    for name, direction, currency, remainder, due in (await session.execute(
            select(Debt.person_name, Debt.direction, Debt.currency, func.sum(Debt.amount - Debt.paid_amount),
                   func.min(Debt.due_date))
            .where(Debt.user_id == user_id, Debt.is_active.is_(True), Debt.status.in_(_OPEN))
            .group_by(Debt.person_name, Debt.direction, Debt.currency))).tuples():
        totals.setdefault(name, {})[direction, currency] = remainder
        nearest_due.setdefault(name, {})[direction, currency] = due
    names, debts = set(), {}
    for debt in await session.scalars(select(Debt).where(Debt.user_id == user_id, Debt.is_active.is_(True))
                                      .order_by(Debt.created_at, Debt.id)):
        names.add(debt.person_name)
        if debt.amount > 0:  # запись человека без долга (вид 4) — не долг
            debts.setdefault(debt.person_name, []).append(debt)
    names.update(await session.scalars(
        select(Transaction.person_name).distinct()
        .where(Transaction.user_id == user_id, Transaction.is_active.is_(True),
               Transaction.source.in_(TransactionRepository.DEBT_SOURCES), Transaction.person_name.is_not(None))))
    return [Person(name, totals.get(name, {}), nearest_due.get(name, {}), tuple(debts.get(name, ())))
            for name in sorted(names)]


async def person_history(session: AsyncSession, *, user_id: int, person_name: str) -> list[Transaction]:
    """История человека для карточки: действующие операции, связанные через debt_links с его не скрытыми долгами
    (у операций бота имени нет), и действующие операции долга с его person_name, как сейчас в карточке, — каждая
    один раз, сначала новые. Человек — точное имя. Только чтение, без commit."""
    linked = (select(DebtLink.transaction_id).join(Debt, Debt.id == DebtLink.debt_id)
              .where(Debt.user_id == user_id, Debt.person_name == person_name, Debt.is_active.is_(True),
                     DebtLink.transaction_id.is_not(None)))
    return list((await session.scalars(
        select(Transaction)
        .where(Transaction.user_id == user_id, Transaction.is_active.is_(True),
               or_(Transaction.id.in_(linked),
                   and_(Transaction.source.in_(TransactionRepository.DEBT_SOURCES),
                        Transaction.person_name == person_name)))
        .order_by(Transaction.date.desc(), Transaction.id.desc()))).all())
