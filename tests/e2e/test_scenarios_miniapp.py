"""Сценарии Mini App на настоящем API и базе через счётчик шагов (tests/scenario_steps.py; docs/PRD.md, раздел 2):
С1 новому (ещё раз — на узбекском в светлой теме), С1 знакомому через «＋», полный возврат с «Отменить», С5.
Данные — демо-засев scripts/seed_demo.py (как в test_debts_wiring.py): Азиз +200 000 UZS, итог «Мне должны»
1 700 000 UZS и 100 USD, «Я должен» 50 USD и 2 000 RUB. Шаги и ошибки каждого сценария пишутся в файл результата
для scripts/metric.py (record) до проверок теста. В конце сценария — снимок (E2E_SHOTS_DIR или папка теста)."""
import os
import re
from pathlib import Path

import pytest

from e2e.conftest import plain
from scenario_steps import Scenario
from scripts.metric import record

expect = pytest.importorskip("playwright.sync_api", reason="нет пакета playwright").expect

# docs/PRD.md, раздел 2: цель по шагам в Mini App
C1_MAX_STEPS, C1_KNOWN_MAX_STEPS, FULL_RETURN_MAX_STEPS, C5_MAX_STEPS = 6, 5, 4, 2
# «Отменить» живёт 6 секунд (pages/Debts.tsx, UNDO_MS): по часам страницы — ещё живо и уже нет
UNDO_ALIVE_MS, UNDO_GONE_MS = 5_500, 6_100
MONEY = re.compile(r"[+−-]\d[\d\s]*(?:,\d+)? [A-Z]{3}")
# Строки экрана С1 из mini_app/src/i18n.ts: лист «Новый долг», раздел «Мне должны», итоги вкладки
C1_TEXT = {
    "ru": {"new": "Новый долг", "name": "Имя человека", "amount": "Сумма", "save": "✓ Сохранить",
           "they": "Мне должны", "totals": "Итого по валютам"},
    "uz": {"new": "Yangi qarz", "name": "Shaxs ismi", "amount": "Miqdor", "save": "✓ Saqlash",
           "they": "Menga qarzdor", "totals": "Valyutalar bo'yicha jami"},
}


def _shot(page, tmp_path, name: str) -> None:
    shots = Path(os.environ.get("E2E_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(shots / f"{name}.png"), full_page=True)


def _pause(page) -> None:
    """Часы страницы стоят (секунда вперёд от их времени): дальше время страницы идёт только по run_for."""
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 1)


def _section(page, title: str):
    """Раздел списка — область с подписью-заголовком: «Мне должны · 2»."""
    return page.get_by_role("region", name=re.compile(rf"^{title}"))


def _issue_links(app, person_name: str) -> list[tuple]:
    """Связи выдачи человека из базы: (долг, операция) — по одной на каждый долг."""
    return [(debt_id, tx_id) for debt_id, tx_id, role, _ in app.links(person_name) if role == "issue"]


@pytest.mark.parametrize("mini_app", [{"lang": "ru", "theme": "dark"}, {"lang": "uz", "theme": "light"}],
                         indirect=True, ids=["ru-dark", "uz-light"])
def test_c1_new_person_debt(mini_app, tmp_path):
    """С1: «Новый долг», имя, 200 000, «Сохранить» (UZS и «Я дал» по умолчанию) — человек в «Мне должны»
    с +200 000 UZS, итог UZS вырос на 200 000 на вкладке и на главной (API), доход и расход месяца те же;
    в базе один долг и одна операция выдачи, связанная именно с ним. Не больше 6 шагов, ошибок нет."""
    words = C1_TEXT[mini_app.lang]
    mini_app.seed()
    page = mini_app.page
    before = mini_app.get("/api/dashboard/")
    assert mini_app.get("/api/debts/persons/Лола")["transactions"] == [], "человек С1 уже есть в засеве"

    run = mini_app.start("С1 новому человеку" if mini_app.lang == "ru" else "С1 новому человеку (uz, светлая)")
    run.press(words["new"], page.get_by_role("button", name=words["new"], exact=True).click)
    sheet = page.get_by_role("dialog", name=words["new"])
    run.fill(words["name"], lambda: sheet.get_by_label(words["name"]).fill("Лола"))
    run.fill(words["amount"], lambda: sheet.get_by_label(words["amount"]).fill("200000"))
    run.press(words["save"], sheet.get_by_role("button", name=words["save"]).click)
    run.wait(lambda: expect(sheet).to_be_hidden())

    row = _section(page, words["they"]).get_by_role("listitem").filter(has_text="Лола")
    run.wait(lambda: expect(row).to_be_visible())
    run.check("+200 000 UZS" in plain(row.inner_text()), "неверный итог", "строка Лолы в «Мне должны»")
    totals = plain(page.get_by_role("region", name=words["totals"]).inner_text())
    run.check("+1 900 000 UZS" in totals, "неверный итог", "итог «Мне должны» UZS на вкладке")

    after = mini_app.get("/api/dashboard/")
    person = mini_app.get("/api/debts/persons/Лола")
    run.check(after["debts"]["by_currency"]["they_owe"]["UZS"]
              == before["debts"]["by_currency"]["they_owe"]["UZS"] + 200_000, "неверный итог", "итог UZS на главной")
    run.check(after["summary"] == before["summary"], "неверный итог", "доход и расход месяца")
    run.check([(d["direction"], d["amount"], d["currency"]) for d in person["debts"]] == [("they_owe", 200_000, "UZS")],
              "неверный итог", "один долг в базе")
    run.check([(t["source"], t["amount"]) for t in person["transactions"]] == [("debt_given", 200_000)],
              "неверный итог", "одна операция выдачи")
    run.check(_issue_links(mini_app, "Лола") == [(person["debts"][0]["id"], person["transactions"][0]["id"])],
              "пропавший итог", "операция выдачи связана с этим долгом")

    _shot(page, tmp_path, f"c1-new-person-{mini_app.lang}")
    record(run)
    assert len(run.steps) <= C1_MAX_STEPS, run.steps
    assert run.errors == [], run.errors


def test_c1_known_person_from_row_plus(mini_app, tmp_path):
    """С1 знакомому: «＋» в строке Азиза (имя и «Я дал» уже стоят), сумма, «Сохранить» — у Азиза +250 000 UZS
    на экране и в базе, второй долг со своей связанной выдачей, итог вкладки +1 750 000 UZS. Не больше 5 шагов."""
    mini_app.seed()
    page = mini_app.page

    run = mini_app.start("С1 знакомому через «＋»")
    run.press("＋ в строке Азиза", page.get_by_role("button", name="Новый долг: Азиз").click)
    sheet = page.get_by_role("dialog", name="Новый долг")
    run.wait(lambda: expect(sheet.get_by_label("Имя человека")).to_have_value("Азиз"))
    run.fill("Сумма", lambda: sheet.get_by_label("Сумма").fill("50000"))
    run.press("Сохранить", sheet.get_by_role("button", name="✓ Сохранить").click)
    run.wait(lambda: expect(sheet).to_be_hidden())

    row = _section(page, "Мне должны").get_by_role("listitem").filter(has_text="Азиз")
    run.wait(lambda: expect(row).to_contain_text("+250 000"))
    run.check("+250 000 UZS" in plain(row.inner_text()), "неверный итог", "строка Азиза в «Мне должны»")
    totals = plain(page.get_by_role("region", name="Итого по валютам").inner_text())
    run.check("+1 750 000 UZS" in totals, "неверный итог", "итог «Мне должны» UZS на вкладке")

    person = mini_app.get("/api/debts/persons/Азиз")
    run.check(person["they_owe"] == {"UZS": 250_000}, "неверный итог", "остаток Азиза в базе")
    run.check([d["amount"] for d in person["debts"]] == [50_000, 200_000], "неверный итог", "второй долг в базе")
    newest_debt, newest_tx = person["debts"][0]["id"], person["transactions"][0]["id"]
    run.check((newest_debt, newest_tx) in _issue_links(mini_app, "Азиз"), "пропавший итог",
              "новая выдача связана с новым долгом")

    _shot(page, tmp_path, "c1-known-person")
    record(run)
    assert len(run.steps) <= C1_KNOWN_MAX_STEPS, run.steps
    assert run.errors == [], run.errors


def test_full_return_close_and_undo(mini_app, tmp_path):
    """Полный возврат: карточка Азиза, «Закрыть» — одна операция возврата на 200 000, в базе остаток 0;
    не больше 4 шагов. «Отменить» на плашке снимает возврат — в базе снова 200 000. База — до закрытия,
    после закрытия и после отмены; ждём состояние плашки и карточки, не паузу.
    Окно «Отменить» — по часам страницы (page.clock), а не по стенным: часы стоят с «Закрыть»; на 5,5 с плашка
    и «Отменить» ещё есть, на 6,1 с (второе «Закрыть») — нет, возврат остаётся."""
    mini_app.seed()
    page = mini_app.page
    page.clock.install()  # таймер плашки (pages/Debts.tsx, UNDO_MS) идёт по этим часам
    before = mini_app.get("/api/debts/persons/Азиз")
    assert before["they_owe"] == {"UZS": 200_000}
    close = page.get_by_role("button", name="Закрыть: долг возвращён полностью, 200 000 UZS")
    note = page.get_by_role("status").filter(has_text="Долг закрыт")
    undo = page.get_by_role("button", name="Отменить")

    run = mini_app.start("Полный возврат")
    run.press("строка Азиза", page.get_by_role("button", name=re.compile(r"^Азиз\s")).first.click)
    run.wait(lambda: expect(page.get_by_role("heading", name="Азиз", level=1)).to_be_visible())
    _pause(page)
    run.press("Закрыть", close.click)
    run.wait(lambda: expect(note).to_have_text("Долг закрыт: 200 000 UZS"))
    # плашка приходит раньше новой карточки (pages/debts/Person.tsx: onClosed, затем load) — ждём карточку
    run.wait(lambda: expect(page.get_by_text("Все закрыты")).to_be_visible())

    closed = mini_app.get("/api/debts/persons/Азиз")
    run.check(closed["they_owe"] == {}, "неверный итог", "остаток Азиза после «Закрыть»")
    run.check([(t["source"], t["amount"]) for t in closed["transactions"]] == [("debt_returned", 200_000),
                                                                             ("debt_given", 200_000)],
              "неверный итог", "одна операция возврата на весь остаток")
    _shot(page, tmp_path, "full-return-closed")

    # «Отменить» — проверка отмены, а не шаг сценария: цель PRD считает шаги до «Закрыть»
    page.clock.run_for(UNDO_ALIVE_MS)
    run.check(note.count() == 1 and undo.is_visible(), "тупик", "плашка и «Отменить» живы на 5,5 с")
    undo.click(timeout=1_000)  # часы стоят: нет кнопки сейчас — не будет и через 30 с
    page.clock.resume()
    run.wait(lambda: expect(close).to_be_visible())
    run.wait(lambda: expect(note).to_have_count(0))
    undone = mini_app.get("/api/debts/persons/Азиз")
    run.check(undone["they_owe"] == before["they_owe"], "неверный итог", "остаток Азиза после «Отменить»")
    run.check([t["source"] for t in undone["transactions"]] == ["debt_given"], "неверный итог",
              "возврат снят после «Отменить»")
    _shot(page, tmp_path, "full-return-undone")

    # конец окна: второе «Закрыть» — не шаг сценария; через 6,1 с плашки и «Отменить» нет, возврат в базе
    _pause(page)
    close.click()
    expect(note).to_have_text("Долг закрыт: 200 000 UZS")
    page.clock.run_for(UNDO_GONE_MS)
    run.check(note.count() == 0 and undo.count() == 0, "тупик", "плашка и «Отменить» ушли на 6,1 с")
    page.clock.resume()
    run.check(mini_app.get("/api/debts/persons/Азиз")["they_owe"] == {}, "неверный итог",
              "возврат остался после конца окна")

    record(run)
    assert len(run.steps) <= FULL_RETURN_MAX_STEPS, run.steps
    assert run.errors == [], run.errors


def test_c5_tab_totals_equal_home_block(mini_app, tmp_path):
    """С5: открыть приложение — блок «Долги» главной; вкладка «Долги» — итоги по валютам; строки равны между собой
    и итогам базы (API главной). Не больше 2 шагов."""
    mini_app.seed()
    page = mini_app.page
    seen = {}

    def open_home() -> None:
        mini_app.open_app()
        block = page.get_by_role("region", name="Долги")
        expect(block).to_contain_text("+1 700 000 UZS")
        seen["home"] = MONEY.findall(plain(block.inner_text()))

    run = Scenario.mini_app("С5 итоги вкладки и главной", open_home, mini_app.open_debts_tab)
    tab = MONEY.findall(plain(page.get_by_role("region", name="Итого по валютам").inner_text()))

    run.check(seen["home"] == tab, "неверный итог", "итоги вкладки равны блоку главной")
    by_currency = mini_app.get("/api/dashboard/")["debts"]["by_currency"]
    expected = {(sign, cur, amount) for sign, side in (("+", "they_owe"), ("−", "i_owe"))
                for cur, amount in by_currency[side].items()}
    shown = {(line[0], line[-3:], float(line[1:-4].replace(" ", "").replace(",", "."))) for line in tab}
    run.check(shown == expected and len(tab) == len(expected), "неверный итог", "итоги вкладки равны итогам базы")

    _shot(page, tmp_path, "c5-totals")
    record(run)
    assert len(run.steps) <= C5_MAX_STEPS, run.steps
    assert run.errors == [], run.errors
