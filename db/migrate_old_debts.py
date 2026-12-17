"""Перенос старых записей долгов в «одну правду» (этап 1б, F2) — один раз, до старта новой версии.

    python -m db.migrate_old_debts           пробный прогон: план и отчёт, в базе ничего не меняется
    python -m db.migrate_old_debts --apply   перенос одной транзакцией; печатает метку запуска
    python -m db.migrate_old_debts --rollback МЕТКА   откат этого запуска одной транзакцией

База — DATABASE_URL настроек приложения. Правила — docs/ARCHITECTURE.md, раздел 3, «Старые записи»: строки debts
и transactions не меняются и не удаляются, добавляются только связи debt_links, документы долгов вида 5 и строки
журнала debt_migration_log; что нельзя связать однозначно, остаётся как есть и попадает в отчёт.
"""
import argparse
import asyncio
import secrets
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Row, make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from config.settings import settings
from core.services.debts import _OPERATIONS, CURRENCIES, _status
from core.utils.tz import now_tashkent
from db.base import Base
from db.models import Debt, DebtLink, DebtLinkRole, DebtMigrationLog, Transaction

DEBTS, OPERATIONS, LINKS, LOG = Debt.__table__, Transaction.__table__, DebtLink.__table__, DebtMigrationLog.__table__
ISSUE, REPAYMENT, LEGACY = DebtLinkRole.ISSUE.value, DebtLinkRole.REPAYMENT.value, DebtLinkRole.LEGACY.value
# источник операции долга → роль её связи и направление долга, как у сервиса и у Mini App v0.9.0
KIND = {source: (role.value, direction) for (role, direction), (_, source, _) in _OPERATIONS.items()}
WINDOW = timedelta(minutes=5)  # долг и его выдачу пишет одно действие — рядом по времени (ДОПУЩЕНИЕ, decisions.md)
ISSUE_TEXT = {"they_owe": "Дал в долг: ", "i_owe": "Взял в долг: "}  # описание выдачи в боте — вид 1
RETURN_TEXT = "Вернул долг: "  # описание дохода «📥 Приход» в боте — виды 2 и 3
DEBT_STATE = ("amount", "paid_amount", "currency", "status", "is_active")
OPERATION_STATE = ("amount", "currency", "is_active")
LINK_STATE = ("debt_id", "transaction_id", "role", "amount")
DIRECTION_TEXT = {"they_owe": "мне должны", "i_owe": "я должен"}
ROW_TEXT = {"link": "связь", "debt": "документ", "old_debt": "долг", "operation": "операция"}  # строки журнала
OPERATION_TEXT = {(ISSUE, "they_owe"): "дал в долг", (ISSUE, "i_owe"): "взял в долг",
                  (REPAYMENT, "they_owe"): "мне вернули", (REPAYMENT, "i_owe"): "я вернул"}


class Refused(Exception):
    """Отказ отката: в базе ничего не изменилось; текст — для владельца."""


@dataclass
class Plan:
    """Что добавит запуск. Документ вида 5 — колонки debts и временный номер id < 0 (настоящий выдаст база);
    связь — колонки debt_links, у связи с документом debt_id — его временный номер."""
    docs: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    notes: dict[tuple[str, int], str] = field(default_factory=dict)  # («debt» или «operation», номер) → почему
    deleted: dict[int, list[int]] = field(default_factory=dict)  # операция → удалённые долги, к которым подходит

    def link(self, debt_id: int, transaction_id: Optional[int], role: str, amount: Decimal) -> None:
        self.links.append(dict(debt_id=debt_id, transaction_id=transaction_id, role=role, amount=amount))

    def document(self, user_id: int, direction: str, issue: Row) -> dict:
        """Документ вида 5 из операции выдачи — сумма, валюта, имя, дата и описание из неё — и его связь issue."""
        doc = dict(id=-(len(self.docs) + 1), user_id=user_id, direction=direction, person_name=issue.person_name,
                   amount=issue.amount, currency=issue.currency, created_at=issue.date,
                   description=issue.description, paid_amount=Decimal(0), status=None, is_active=True)
        self.docs.append(doc)
        self.link(doc["id"], issue.id, ISSUE, issue.amount)
        return doc


def _numbers(rows) -> str:
    return ", ".join(f"№{row.id}" for row in rows)


def _paid(debt: Row) -> Decimal:
    return debt.paid_amount or Decimal(0)


def _returned_by(operation: Row) -> Optional[str]:
    """Чей возврат: person_name из Mini App и API, у бота — имя из описания «Вернул долг: …»."""
    if operation.person_name is not None:
        return operation.person_name
    if (operation.description or "").startswith(RETURN_TEXT):
        return operation.description[len(RETURN_TEXT):]
    return None


def _issue_fits(debt: Row, operation: Row) -> bool:
    """Операция — выдача этого долга: те же сумма и валюта, записаны рядом по времени, а по источнику, имени
    и описанию — вид 1, 3 или 6 (раздел 3)."""
    if ((operation.amount, operation.currency) != (debt.amount, debt.currency)
            or abs(operation.created_at - debt.created_at) > WINDOW):
        return False
    role, direction = KIND[operation.source]
    if operation.person_name is not None:  # вид 6: POST /api/debts/
        return role == ISSUE and direction == debt.direction and operation.person_name == debt.person_name
    if role == ISSUE:  # вид 1: бот, имя только в описании
        return direction == debt.direction and operation.description == ISSUE_TEXT[direction] + debt.person_name
    # вид 3: «📥 Приход» без долга «мне должны» — долг «я должен» «Приход» и доход «Вернул долг: …»
    return (operation.source == "debt_returned" and debt.direction == "i_owe" and debt.description == "Приход"
            and operation.description == RETURN_TEXT + debt.person_name)


def _return_fits(debt: Row, operation: Row) -> bool:
    """Возврат мог погасить этот долг (виды 2 и 7): роль и направление — по источнику, тот же человек и валюта,
    долг записан раньше возврата."""
    return (KIND[operation.source] == (REPAYMENT, debt.direction) and debt.person_name == _returned_by(operation)
            and debt.currency == operation.currency and debt.created_at <= operation.created_at)


def _open_then(debt: Row, operation: Row, returns: list[Row], covered: dict[int, Decimal]) -> bool:
    """Был ли долг наверняка открыт, когда бот записал возврат: даже если более ранние возвраты с person_name,
    которые к нему подходят (вид 7: /pay гасил выбранный долг), гасили именно его, остаток был. Иначе долг мог
    быть уже закрыт, и бот гасил другой."""
    earlier = sum((other.amount for other in returns if other.person_name is not None
                   and other.created_at < operation.created_at and _return_fits(debt, other)), Decimal(0))
    return covered[debt.id] + earlier < debt.amount


def _link_issues(plan: Plan, debts: list[Row], free: list[Row], issued: set[int]) -> list[Row]:
    """Виды 1, 3, 6: выдача связывается с долгом, только если они подходят друг другу однозначно. Возвращает
    операции, которые остались свободными."""
    targets = [debt for debt in debts if debt.is_active and debt.amount > 0 and debt.id not in issued]
    fits = {debt.id: [op for op in free if _issue_fits(debt, op)] for debt in targets}
    claims = defaultdict(list)  # операция → долги, к которым она подходит
    for debt in targets:
        for op in fits[debt.id]:
            claims[op.id].append(debt)
    taken = set(claims)  # подошедшая к долгу операция — либо его выдача, либо неоднозначна: в другие шаги не идёт
    for debt in targets:
        ops = fits[debt.id]
        if len(ops) == 1 and len(claims[ops[0].id]) == 1:
            plan.link(debt.id, ops[0].id, ISSUE, debt.amount)
        elif ops:
            plan.notes[("debt", debt.id)] = f"неоднозначно: подходят операции {_numbers(ops)}"
            for op in ops:
                plan.notes[("operation", op.id)] = f"неоднозначно: подходит к долгам {_numbers(claims[op.id])}"
    deleted = [debt for debt in debts if not debt.is_active and debt.amount > 0]
    for op in free:
        gone = [debt for debt in deleted if _issue_fits(debt, op)] if op.id not in taken else []
        if gone:
            plan.deleted[op.id] = [debt.id for debt in gone]
            taken.add(op.id)
    return [op for op in free if op.id not in taken]


def _link_repayments(plan: Plan, debts: list[Row], free: list[Row], covered: dict[int, Decimal]) -> list[Row]:
    """Виды 2 и 7: возврат связывается с долгом человека, у которого paid_amount ещё не покрыт связями, — не больше
    непокрытой части; остаток возврата — переплата, без связи. Сначала возвраты бота: они точно вошли в paid_amount.
    Бот гасил самый новый открытый долг человека — из нескольких подходящих берётся он, если наверняка был открыт
    в момент возврата, иначе возврат неоднозначен. Возврат с person_name к нескольким долгам неоднозначен,
    ни к одному — идёт в документы вида 5. Удалённый долг забирает возврат в отчёт по тому же правилу: по нему
    погашено больше, чем покрыто связями, — иначе возврат его не гасил (так у скрытой записи человека вида 4
    с суммой 0). Возвращает свободные операции."""
    returns = sorted((op for op in free if KIND[op.source][0] == REPAYMENT),
                     key=lambda op: (op.person_name is not None, op.created_at, op.id))
    taken = set()
    for op in returns:
        fit = [debt for debt in debts
               if debt.is_active and _paid(debt) > covered[debt.id] and _return_fits(debt, op)]
        if op.person_name is None and len(fit) > 1:
            newest = max(fit, key=lambda debt: (debt.created_at, debt.id))
            fit = [newest] if _open_then(newest, op, returns, covered) else fit
        if len(fit) == 1:
            part = min(op.amount, _paid(fit[0]) - covered[fit[0].id])
            plan.link(fit[0].id, op.id, REPAYMENT, part)
            covered[fit[0].id] += part
        elif fit:
            plan.notes[("operation", op.id)] = f"неоднозначно: подходит к долгам {_numbers(fit)}"
        elif gone := [debt for debt in debts
                      if not debt.is_active and _paid(debt) > covered[debt.id] and _return_fits(debt, op)]:
            plan.deleted[op.id] = [debt.id for debt in gone]
        elif op.person_name is None:
            plan.notes[("operation", op.id)] = "долг, который гасил этот возврат, не найден"
        else:
            continue
        taken.add(op.id)
    return [op for op in free if op.id not in taken]


def _link_legacy(plan: Plan, debts: list[Row], covered: dict[int, Decimal], legacy: set[int]) -> None:
    """Непокрытая связями часть paid_amount — одной связью legacy без операции: погашено раньше, операция
    не найдена. Связей больше paid_amount или вторая legacy — не правится, только в отчёт."""
    for debt in debts:
        gap = _paid(debt) - covered[debt.id]
        if not debt.is_active or gap == 0:
            continue
        if gap > 0 and debt.id not in legacy:
            plan.link(debt.id, None, LEGACY, gap)
            covered[debt.id] += gap
        else:
            plan.notes[("debt", debt.id)] = f"погашено {_paid(debt)}, а по связям {covered[debt.id]}"


def _without_issue(plan: Plan, debts: list[Row], issued: set[int]) -> dict[tuple, list[Row]]:
    """Действующие долги с суммой, у которых нет выдачи и после этого запуска: (имя, направление, валюта) → долги."""
    issued = issued | {link["debt_id"] for link in plan.links if link["role"] == ISSUE}
    found = defaultdict(list)
    for debt in debts:
        if debt.is_active and debt.amount > 0 and debt.id not in issued:
            found[(debt.person_name, debt.direction, debt.currency)].append(debt)
    return found


def _create_documents(plan: Plan, user_id: int, free: list[Row], without_issue: dict[tuple, list[Row]]) -> None:
    """Вид 5: операции с person_name, не подошедшие к строкам debts, — документ на каждую выдачу; возвраты человека
    в той же валюте и направлении — по документам, сначала самые старые, каждому не больше остатка. Если у человека
    в той же валюте и направлении есть долг без найденной выдачи, его операции могли быть выдачей этого долга
    (например, сумму выдачи потом правили): документов нет, иначе долг удвоился бы, — операции в отчёт."""
    groups = defaultdict(list)
    for op in free:
        if op.person_name is not None:
            groups[(op.person_name, KIND[op.source][1], op.currency)].append(op)
    for (name, direction, currency), ops in sorted(groups.items()):
        if (name, direction, currency) in without_issue:
            for op in ops:
                plan.notes[("operation", op.id)] = (
                    f"у человека есть долг {_numbers(without_issue[(name, direction, currency)])} без найденной "
                    "выдачи — документ не создан, чтобы не удвоить долг")
            continue
        in_order = sorted(ops, key=lambda op: (op.date, op.id))
        docs = [plan.document(user_id, direction, op) for op in in_order if KIND[op.source][0] == ISSUE]
        for op in (op for op in in_order if KIND[op.source][0] == REPAYMENT):
            left = op.amount
            for doc in docs:
                part = min(left, doc["amount"] - doc["paid_amount"])
                if part > 0:
                    plan.link(doc["id"], op.id, REPAYMENT, part)
                    doc["paid_amount"] += part
                    left -= part
            if left == op.amount:
                plan.notes[("operation", op.id)] = "возврат без выдачи: у человека нет долга с остатком"
        for doc in docs:
            doc["status"] = _status(doc["amount"], doc["paid_amount"])


def plan_migration(debts: list[Row], operations: list[Row], links: list[Row]) -> Plan:
    """План переноса по каждому пользователю отдельно: сначала связи с существующими строками debts (виды 1–3,
    6, 7) и legacy, потом документы вида 5 — так ни один долг не удваивается (раздел 3). Уже связанное
    пропускает, поэтому повторный запуск ничего не добавляет."""
    plan = Plan()
    linked = {link.transaction_id for link in links}
    issued = {link.debt_id for link in links if link.role == ISSUE}
    legacy = {link.debt_id for link in links if link.role == LEGACY}
    active = {op.id for op in operations if op.is_active}
    covered = defaultdict(Decimal)  # покрыто связями — как _repaid сервиса: repayment действующих операций и legacy
    for link in links:
        if link.role == LEGACY or link.role == REPAYMENT and link.transaction_id in active:
            covered[link.debt_id] += link.amount
    debts_of, operations_of = defaultdict(list), defaultdict(list)
    for debt in debts:
        debts_of[debt.user_id].append(debt)
    for op in operations:
        if op.is_active and op.id not in linked:
            operations_of[op.user_id].append(op)
    for user_id in sorted({*debts_of, *operations_of}):
        free = _link_issues(plan, debts_of[user_id], operations_of[user_id], issued)
        free = _link_repayments(plan, debts_of[user_id], free, covered)
        _link_legacy(plan, debts_of[user_id], covered, legacy)
        _create_documents(plan, user_id, free, _without_issue(plan, debts_of[user_id], issued))
    return plan


async def _load(conn: AsyncConnection) -> tuple[list[Row], list[Row], list[Row]]:
    """Все долги, все операции долгов и связи; на базе v0.9.0 таблицы связей ещё нет — связей нет."""
    has_links = await conn.run_sync(lambda sync_conn: inspect(sync_conn).has_table(LINKS.name))
    debts = (await conn.execute(select(DEBTS).order_by(DEBTS.c.id))).all()
    operations = (await conn.execute(
        select(OPERATIONS).where(OPERATIONS.c.source.in_(list(KIND))).order_by(OPERATIONS.c.id))).all()
    links = (await conn.execute(select(LINKS).order_by(LINKS.c.id))).all() if has_links else []
    return debts, operations, links


def _money(amount: Decimal) -> str:
    return f"{amount.normalize():,f}".replace(",", " ")


def _debt_text(debt: dict) -> str:
    number = f"долг №{debt['id']}" if debt["id"] > 0 else "новый долг вида 5"
    return (f"{number} (пользователь {debt['user_id']}): {debt['person_name']} — "
            f"{DIRECTION_TEXT.get(debt['direction'], debt['direction'])} {_money(debt['amount'])} {debt['currency']}")


def _operation_text(op: dict) -> str:
    who = " ".join(part for part in (op["person_name"], op["description"] and f"«{op['description']}»") if part)
    return (f"операция №{op['id']} (пользователь {op['user_id']}, {op['date'] or op['created_at']:%d.%m.%Y}): "
            f"{who} — {OPERATION_TEXT[KIND[op['source']]]} {_money(op['amount'])} {op['currency']}")


def report(debts: list[dict], operations: list[dict], links: list[dict], plan: Plan) -> list[str]:
    """Отчёт для владельца о базе после переноса — поэтому у повторного запуска он тот же (раздел 3): что осталось
    без связи и почему, переплаты, коды валют не из списка, долги, где найденных возвратов больше или меньше
    paid_amount, операции к удалённым долгам, что не переносится."""
    active = {op["id"]: op for op in operations if op["is_active"]}
    linked, last = defaultdict(Decimal), {}  # операция → сумма её связей и долг её последней связи
    found = defaultdict(Decimal)  # долг → найденные возвраты: связи repayment и переплаты сверх него
    issued, legacy = set(), set()
    for link in links:
        issued.update([link["debt_id"]] if link["role"] == ISSUE else [])
        legacy.update([link["debt_id"]] if link["role"] == LEGACY else [])
        if link["transaction_id"] in active:
            linked[link["transaction_id"]] += link["amount"]
            last[link["transaction_id"]] = link["debt_id"]
            found[link["debt_id"]] += link["amount"] if link["role"] == REPAYMENT else 0
    overpaid = [op for op in active.values() if 0 < linked[op["id"]] < op["amount"]]
    for op in overpaid:
        found[last[op["id"]]] += op["amount"] - linked[op["id"]]
    live = sorted((debt for debt in debts if debt["is_active"]), key=lambda debt: (debt["id"] < 0, abs(debt["id"])))
    unlinked = [f"{_debt_text(debt)} — {plan.notes.get(('debt', debt['id']), 'выдача не найдена')}"
                for debt in live if debt["amount"] > 0 and debt["id"] not in issued]
    unlinked += [f"{_operation_text(op)} — {plan.notes.get(('operation', op['id']), 'долг не найден')}"
                 for op in active.values() if not linked[op["id"]] and op["id"] not in plan.deleted]
    mismatched = []
    for debt in live:
        paid, returns = debt["paid_amount"] or Decimal(0), found[debt["id"]]
        if returns > paid:
            mismatched.append(f"{_debt_text(debt)} — погашено {_money(paid)}, найдено возвратов {_money(returns)}: "
                              f"больше на {_money(returns - paid)}, сверх долга — переплата")
        elif returns < paid:
            rest = "разница — связью legacy" if debt["id"] in legacy else "разница не покрыта связью"
            mismatched.append(f"{_debt_text(debt)} — погашено {_money(paid)}, найдено возвратов {_money(returns)}: "
                              f"меньше на {_money(paid - returns)}, {rest}")
    sections = {
        "Несвязанное": unlinked,
        "Переплаты": [f"{_operation_text(op)} — связано {_money(linked[op['id']])}, "
                      f"сверх долга {_money(op['amount'] - linked[op['id']])}" for op in overpaid],
        f"Коды валют не из списка {', '.join(CURRENCIES)} (переносятся как есть)":
            [_debt_text(debt) for debt in live if debt["currency"] not in CURRENCIES],
        "Долги, где найденных возвратов больше или меньше paid_amount": mismatched,
        "Операции к удалённым долгам": [f"{_operation_text(active[op_id])} — удалён долг "
                                        f"{', '.join(f'№{debt_id}' for debt_id in debt_ids)}"
                                        for op_id, debt_ids in sorted(plan.deleted.items())],
    }
    lines = ["", "Отчёт"]
    for title, items in sections.items():
        lines += [f"{title} — {len(items)}:" if items else f"{title} — нет."] + [f"  {item}" for item in items]
    return lines + [
        f"Остаются без связей, как есть: удалённые долги — {sum(not debt['is_active'] for debt in debts)}, "
        f"удалённые операции долгов — {sum(not op['is_active'] for op in operations)}, люди без долга (вид 4) — "
        f"{sum(bool(debt['is_active']) and debt['amount'] == 0 for debt in debts)}.",
        "Возвраты, записанные обычным доходом или расходом (вид 9), скрипт не ищет: по данным их не отличить "
        "от дохода, владелец правит их вручную."]


def _dicts(rows: list[Row]) -> list[dict]:
    return [dict(row._mapping) for row in rows]


def _json(value):
    return str(value) if isinstance(value, Decimal) else value


async def _states(conn: AsyncConnection, action: str, ids: list[int]) -> dict[int, dict]:
    """Состояние строк, которое журнал запоминает после запуска, а откат сверяет: у связи — её поля, у долга
    и операции — денежные поля и номера всех их связей."""
    if action == "link":
        rows = (await conn.execute(select(LINKS).where(LINKS.c.id.in_(ids)))).all()
        return {row.id: {name: _json(row._mapping[name]) for name in LINK_STATE} for row in rows}
    table, names, column = ((OPERATIONS, OPERATION_STATE, LINKS.c.transaction_id) if action == "operation"
                            else (DEBTS, DEBT_STATE, LINKS.c.debt_id))
    links = defaultdict(list)
    for owner, link_id in await conn.execute(select(column, LINKS.c.id).where(column.in_(ids)).order_by(LINKS.c.id)):
        links[owner].append(link_id)
    rows = (await conn.execute(select(table).where(table.c.id.in_(ids)))).all()
    return {row.id: {**{name: _json(row._mapping[name]) for name in names}, "links": links[row.id]} for row in rows}


async def _write(conn: AsyncConnection, plan: Plan, label: str) -> None:
    """Документы, связи и журнал запуска: созданные связи и документы, старые долги и операции, которые он связал."""
    ids = {}
    for doc in plan.docs:
        values = {name: value for name, value in doc.items() if name != "id"}
        ids[doc["id"]] = await conn.scalar(DEBTS.insert().values(values).returning(DEBTS.c.id))
    link_ids = []
    for link in plan.links:
        values = {**link, "debt_id": ids.get(link["debt_id"], link["debt_id"])}
        link_ids.append(await conn.scalar(LINKS.insert().values(values).returning(LINKS.c.id)))
    touched = {
        "link": link_ids,
        "debt": list(ids.values()),
        "old_debt": sorted({link["debt_id"] for link in plan.links if link["debt_id"] > 0}),
        "operation": sorted({link["transaction_id"] for link in plan.links if link["transaction_id"] is not None}),
    }
    for action, row_ids in touched.items():
        if row_ids:
            states = await _states(conn, action, row_ids)
            await conn.execute(LOG.insert(), [dict(label=label, action=action, row_id=row_id, state=states[row_id])
                                              for row_id in row_ids])


def _summary(plan: Plan) -> str:
    roles = Counter(link["role"] for link in plan.links)
    return (f"связей выдачи (issue) — {roles[ISSUE]}, возврата (repayment) — {roles[REPAYMENT]}, «погашено раньше» "
            f"(legacy) — {roles[LEGACY]}; документов вида 5 — {len(plan.docs)}.")


async def _dry_run(conn: AsyncConnection) -> list[str]:
    """Только чтение: транзакция READ ONLY с одним снимком базы — записать в ней база не даст."""
    await conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    debts, operations, links = await _load(conn)
    plan = plan_migration(debts, operations, links)
    return (["Пробный прогон — в базе ничего не изменено. Перенести: python -m db.migrate_old_debts --apply",
             f"Будет добавлено: {_summary(plan)}"]
            + report(_dicts(debts) + plan.docs, _dicts(operations), _dicts(links) + plan.links, plan))


async def _apply(conn: AsyncConnection) -> list[str]:
    """Перенос в одной транзакции. Пока она идёт, долги, операции и связи никто не меняет (EXCLUSIVE: читать можно,
    писать и блокировать строки — нет). Таблиц пилота на базе v0.9.0 ещё нет: их создаёт эта же транзакция."""
    await conn.execute(text("LOCK TABLE debts, transactions IN EXCLUSIVE MODE"))
    await conn.run_sync(Base.metadata.create_all, tables=[LINKS, LOG])
    await conn.execute(text("LOCK TABLE debt_links, debt_migration_log IN EXCLUSIVE MODE"))
    plan = plan_migration(*await _load(conn))
    if not plan.links:
        return (["Переносить нечего: всё, что можно связать, уже связано. Ничего не записано."]
                + report(*map(_dicts, await _load(conn)), plan))
    label = f"{now_tashkent():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    await _write(conn, plan, label)
    return ([f"Перенос записан, метка {label}. Откат: python -m db.migrate_old_debts --rollback {label}",
             f"Добавлено: {_summary(plan)}"] + report(*map(_dicts, await _load(conn)), plan))


async def _rollback(conn: AsyncConnection, label: str) -> list[str]:
    """Откат запуска по метке: удаляет только его связи, документы вида 5 и строки журнала. Если после запуска эти
    записи уже менял сервис — новые или снятые связи, «Отменить», правка, удаление, — откат отказывает и ничего
    не удаляет: иначе он стёр бы то, что сделано после переноса."""
    if not await conn.run_sync(lambda sync_conn: inspect(sync_conn).has_table(LOG.name)):
        raise Refused(f"Метка {label} не найдена: перенос в этой базе не записывался")
    await conn.execute(text("LOCK TABLE debts, transactions, debt_links, debt_migration_log IN EXCLUSIVE MODE"))
    entries = defaultdict(list)
    for entry in (await conn.execute(select(LOG).where(LOG.c.label == label).order_by(LOG.c.id))).all():
        entries[entry.action].append(entry)
    if not entries:
        raise Refused(f"Метка {label} не найдена: такого запуска --apply в журнале нет")
    changed = []
    for action, items in entries.items():
        states = await _states(conn, action, [entry.row_id for entry in items])
        changed += [f"{ROW_TEXT[action]} №{entry.row_id}" for entry in items if states.get(entry.row_id) != entry.state]
    if changed:
        raise Refused(f"Откат {label} отменён, ничего не удалено: после переноса изменились {', '.join(changed)}. "
                      "Вернуть базу можно из резервной копии, сделанной перед переносом.")
    link_ids, doc_ids = [entry.row_id for entry in entries["link"]], [entry.row_id for entry in entries["debt"]]
    await conn.execute(LINKS.delete().where(LINKS.c.id.in_(link_ids)))
    await conn.execute(DEBTS.delete().where(DEBTS.c.id.in_(doc_ids)))
    await conn.execute(LOG.delete().where(LOG.c.label == label))
    return [f"Откат {label}: удалено связей — {len(link_ids)}, документов вида 5 — {len(doc_ids)}; строки debts "
            "и transactions — как до переноса."]


async def run(url, *, apply: bool = False, rollback: Optional[str] = None) -> str:
    """Пробный прогон, перенос (apply) или откат по метке (rollback) на базе url; возвращает текст для владельца.
    Отказ отката — Refused, сбой — исключение; транзакция тогда откатывается, и в базе ничего не меняется."""
    engine = create_async_engine(url, poolclass=NullPool, hide_parameters=True)
    try:
        async with engine.connect() as conn:
            lines = [f"База: {make_url(url).render_as_string(hide_password=True)}"]
            if rollback is not None:
                lines += await _rollback(conn, rollback)
            else:
                lines += await (_apply(conn) if apply else _dry_run(conn))
            await (conn.commit() if apply or rollback is not None else conn.rollback())
        return "\n".join(lines)
    finally:
        await engine.dispose()


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m db.migrate_old_debts",
                                     description="Перенос старых записей долгов (этап 1б). Без ключей — пробный "
                                                 "прогон.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="перенести: записать связи, документы и журнал")
    mode.add_argument("--rollback", metavar="МЕТКА", help="откатить запуск --apply с этой меткой")
    args = parser.parse_args(argv)
    try:
        print(asyncio.run(run(settings.database_url, apply=args.apply, rollback=args.rollback)))
    except Refused as refused:
        sys.exit(str(refused))


if __name__ == "__main__":
    main()
