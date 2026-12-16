"""
Чистые функции генерации Excel-отчётов.
Не зависят от БД и бота — принимают данные, возвращают BytesIO.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Side, Border
from openpyxl.utils import get_column_letter

# ── Цвета (hex без #) ──────────────────────────────────────────────────────
ACCENT   = "5B6EFE"
GREEN    = "00D4AA"
RED      = "FF4757"
GRAY_BG  = "F2F4FF"
WHITE    = "FFFFFF"
DARK     = "1A1A2E"


def _header_fill() -> PatternFill:
    return PatternFill("solid", fgColor=ACCENT)


def _thin_border() -> Border:
    s = Side(style="thin", color="DDDDDD")
    return Border(left=s, right=s, top=s, bottom=s)


def _set_col_widths(ws, widths: dict[int, int]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width


# ── Отчёт по транзакциям ────────────────────────────────────────────────────
def build_transaction_report(transactions: list[Any], period_label: str) -> BytesIO:
    """
    Колонки: Дата | Категория | Описание | Приход (+) | Расход (−) | Баланс
    Транзакции должны быть отсортированы ASC по дате (get_all_for_report).
    """
    wb = Workbook()
    ws = wb.active
    ws.title = period_label[:31]  # Excel ограничивает имя листа 31 символом

    # ── Заголовок листа ──
    ws.merge_cells("A1:F1")
    title_cell = ws["A1"]
    title_cell.value = f"Отчёт по транзакциям — {period_label}"
    title_cell.font = Font(bold=True, size=13, color=WHITE)
    title_cell.fill = _header_fill()
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # ── Заголовки колонок ──
    headers = ["Дата", "Категория", "Описание", "Приход (+)", "Расход (−)", "Баланс"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=col, value=h)
        cell.font = Font(bold=True, color=WHITE)
        cell.fill = _header_fill()
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _thin_border()
    ws.row_dimensions[2].height = 20

    # ── Данные ──
    balance = 0.0
    total_income = 0.0
    total_expense = 0.0

    for i, tx in enumerate(transactions, start=3):
        amount = float(tx.amount)
        is_income = tx.type == "income"

        if is_income:
            balance += amount
            total_income += amount
            income_val, expense_val = amount, None
        else:
            balance -= amount
            total_expense += amount
            income_val, expense_val = None, amount

        row_data = [
            tx.date.strftime("%d.%m.%Y"),
            tx.category or "",
            tx.description or "",
            income_val,
            expense_val,
            round(balance, 2),
        ]
        for col, val in enumerate(row_data, 1):
            cell = ws.cell(row=i, column=col, value=val)
            cell.border = _thin_border()
            cell.alignment = Alignment(vertical="center")
            if col == 4 and val is not None:
                cell.font = Font(color=GREEN)
                cell.number_format = "#,##0.00"
            elif col == 5 and val is not None:
                cell.font = Font(color=RED)
                cell.number_format = "#,##0.00"
            elif col == 6:
                cell.number_format = "#,##0.00"
                cell.font = Font(color=GREEN if balance >= 0 else RED, bold=True)
            if i % 2 == 0:
                if col not in (4, 5, 6):
                    cell.fill = PatternFill("solid", fgColor=GRAY_BG)

    # ── Итоговая строка ──
    footer_row = len(transactions) + 3
    ws.merge_cells(f"A{footer_row}:C{footer_row}")
    total_label = ws.cell(row=footer_row, column=1, value="ИТОГО")
    total_label.font = Font(bold=True, color=WHITE)
    total_label.fill = _header_fill()
    total_label.alignment = Alignment(horizontal="center")

    inc_cell = ws.cell(row=footer_row, column=4, value=round(total_income, 2))
    inc_cell.font = Font(bold=True, color=GREEN)
    inc_cell.fill = _header_fill()
    inc_cell.number_format = "#,##0.00"

    exp_cell = ws.cell(row=footer_row, column=5, value=round(total_expense, 2))
    exp_cell.font = Font(bold=True, color=RED)
    exp_cell.fill = _header_fill()
    exp_cell.number_format = "#,##0.00"

    net_cell = ws.cell(row=footer_row, column=6, value=round(balance, 2))
    net_cell.font = Font(bold=True, color=WHITE)
    net_cell.fill = _header_fill()
    net_cell.number_format = "#,##0.00"

    # ── Ширина колонок ──
    _set_col_widths(ws, {1: 13, 2: 22, 3: 32, 4: 15, 5: 15, 6: 15})

    # ── Закрепить шапку ──
    ws.freeze_panes = "A3"

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ── Отчёт по должнику ───────────────────────────────────────────────────────
_DEBT_SOURCE_LABELS = {
    "debt_given":    "Дал в долг",
    "debt_taken":    "Взял в долг",
    "debt_returned": "Вернули долг",
    "debt_paid":     "Погасил долг",
}

def _debts_to_synthetic_events(debts: list[Any]) -> list[tuple]:
    """
    Строит список событий из записей долгов когда транзакций нет.
    Возвращает: [(date, label, amount, direction_hint)]
    """
    events = []
    for d in sorted(debts, key=lambda x: x.created_at):
        amount = float(d.amount)
        paid   = float(d.paid_amount)
        if d.direction == "they_owe":
            events.append((d.created_at, "Дал в долг", amount, "debt_given"))
            if paid > 0:
                label = "Вернули долг" + (" (полностью)" if d.status == "closed" else " (частично)")
                events.append((d.created_at, label, paid, "debt_returned"))
        else:
            events.append((d.created_at, "Взял в долг", amount, "debt_taken"))
            if paid > 0:
                label = "Погасил долг" + (" (полностью)" if d.status == "closed" else " (частично)")
                events.append((d.created_at, label, paid, "debt_paid"))
    return events


def build_debt_report(person_name: str, transactions: list[Any], debts: list[Any] | None = None) -> BytesIO:
    """
    Колонки: Дата | Событие | Сумма | Сальдо
    Сальдо: >0 — мне должны, <0 — я должен.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = person_name[:31]

    # ── Заголовок листа ──
    ws.merge_cells("A1:D1")
    title_cell = ws["A1"]
    title_cell.value = f"Отчёт по долгу — {person_name}"
    title_cell.font = Font(bold=True, size=13, color=WHITE)
    title_cell.fill = _header_fill()
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # ── Заголовки колонок ──
    headers = ["Дата", "Событие", "Сумма", "Сальдо"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=col, value=h)
        cell.font = Font(bold=True, color=WHITE)
        cell.fill = _header_fill()
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _thin_border()
    ws.row_dimensions[2].height = 20

    # ── Данные ──
    # Если транзакций нет — строим синтетические события из записей долгов
    if transactions:
        # get_by_person возвращает DESC — разворачиваем здесь
        events: list[tuple] = [
            (tx.date, _DEBT_SOURCE_LABELS.get(tx.source or "", tx.source or ""), float(tx.amount), tx.source or "")
            for tx in reversed(transactions)
        ]
    else:
        events = _debts_to_synthetic_events(debts or [])

    saldo = 0.0
    total_given = 0.0
    total_returned = 0.0

    for i, (date, label, amount, source) in enumerate(events, start=3):
        if source == "debt_given":
            saldo += amount
            total_given += amount
        elif source == "debt_returned":
            saldo -= amount
            total_returned += amount
        elif source == "debt_taken":
            saldo -= amount
            total_given += amount
        elif source == "debt_paid":
            saldo += amount
            total_returned += amount

        date_str = date.strftime("%d.%m.%Y") if hasattr(date, "strftime") else str(date)
        row_data = [
            date_str,
            label,
            amount,
            round(saldo, 2),
        ]
        for col, val in enumerate(row_data, 1):
            cell = ws.cell(row=i, column=col, value=val)
            cell.border = _thin_border()
            cell.alignment = Alignment(vertical="center")
            if col == 3:
                cell.number_format = "#,##0.00"
            elif col == 4:
                cell.number_format = "#,##0.00"
                cell.font = Font(color=GREEN if saldo >= 0 else RED, bold=True)
            if i % 2 == 0:
                if col not in (3, 4):
                    cell.fill = PatternFill("solid", fgColor=GRAY_BG)

    # ── Итоговые строки ──
    fr = len(events) + 3
    summary_rows = [
        ("Всего выдано / взято в долг", total_given),
        ("Всего возвращено / погашено", total_returned),
        ("Итоговое сальдо", round(saldo, 2)),
    ]
    for idx, (label, val) in enumerate(summary_rows):
        row = fr + idx
        ws.merge_cells(f"A{row}:B{row}")
        lbl = ws.cell(row=row, column=1, value=label)
        lbl.font = Font(bold=True, color=WHITE)
        lbl.fill = _header_fill()
        lbl.alignment = Alignment(horizontal="left")

        val_cell = ws.cell(row=row, column=3, value=val)
        val_cell.font = Font(bold=True, color=WHITE)
        val_cell.fill = _header_fill()
        val_cell.number_format = "#,##0.00"

        # Сальдо — цветное
        if idx == 2:
            saldo_cell = ws.cell(row=row, column=4, value=val)
            saldo_cell.font = Font(bold=True, color=GREEN if val >= 0 else RED)
            saldo_cell.fill = _header_fill()
            saldo_cell.number_format = "#,##0.00"

    _set_col_widths(ws, {1: 13, 2: 22, 3: 16, 4: 16})
    ws.freeze_panes = "A3"

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ── Отчёт по кредитам ───────────────────────────────────────────────────────
def build_credit_report(credits: list[Any]) -> BytesIO:
    """
    Колонки: Банк | Сумма | Оплачено | Остаток | Ежемес. платёж | Ставка % | Начало | Следующий платёж | Статус
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Кредиты"

    # ── Заголовок листа ──
    ws.merge_cells("A1:I1")
    title_cell = ws["A1"]
    title_cell.value = "Отчёт по кредитам"
    title_cell.font = Font(bold=True, size=13, color=WHITE)
    title_cell.fill = _header_fill()
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # ── Заголовки колонок ──
    headers = ["Банк", "Сумма", "Оплачено", "Остаток", "Ежемес.", "Ставка %", "Начало", "След. платёж", "Статус"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=col, value=h)
        cell.font = Font(bold=True, color=WHITE)
        cell.fill = _header_fill()
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _thin_border()
    ws.row_dimensions[2].height = 20

    total_debt = 0.0
    total_paid = 0.0

    for i, c in enumerate(credits, start=3):
        total_amount = float(c.total_amount)
        paid_amount  = float(c.paid_amount)
        remaining    = total_amount - paid_amount
        total_debt  += remaining
        total_paid  += paid_amount

        start_str = c.start_date.strftime("%d.%m.%Y") if c.start_date else ""
        next_str  = c.next_payment_date.strftime("%d.%m.%Y") if c.next_payment_date else "—"
        status    = "Закрыт ✓" if not c.is_active else "Активен"

        row_data = [
            c.bank_name,
            total_amount,
            paid_amount,
            remaining,
            float(c.monthly_payment) if c.monthly_payment else None,
            float(c.interest_rate) if c.interest_rate else None,
            start_str,
            next_str,
            status,
        ]
        for col, val in enumerate(row_data, 1):
            cell = ws.cell(row=i, column=col, value=val)
            cell.border = _thin_border()
            cell.alignment = Alignment(vertical="center")
            if col in (2, 3, 4, 5):
                cell.number_format = "#,##0.00"
            if col == 3:
                cell.font = Font(color=GREEN)
            elif col == 4:
                cell.font = Font(color=RED if remaining > 0 else GREEN, bold=True)
            elif col == 9:
                cell.font = Font(color=GREEN if not c.is_active else WHITE)
            if i % 2 == 0 and col not in (3, 4):
                cell.fill = PatternFill("solid", fgColor=GRAY_BG)

    # ── Итоговая строка ──
    fr = len(credits) + 3
    ws.merge_cells(f"A{fr}:C{fr}")
    lbl = ws.cell(row=fr, column=1, value="ИТОГО")
    lbl.font = Font(bold=True, color=WHITE)
    lbl.fill = _header_fill()
    lbl.alignment = Alignment(horizontal="center")

    paid_cell = ws.cell(row=fr, column=3, value=round(total_paid, 2))
    paid_cell.font = Font(bold=True, color=GREEN)
    paid_cell.fill = _header_fill()
    paid_cell.number_format = "#,##0.00"

    debt_cell = ws.cell(row=fr, column=4, value=round(total_debt, 2))
    debt_cell.font = Font(bold=True, color=RED)
    debt_cell.fill = _header_fill()
    debt_cell.number_format = "#,##0.00"

    _set_col_widths(ws, {1: 22, 2: 16, 3: 16, 4: 16, 5: 14, 6: 10, 7: 13, 8: 16, 9: 12})
    ws.freeze_panes = "A3"

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
