"""Сценарии Mini App на настоящем API и базе через счётчик шагов (tests/scenario_steps.py; docs/PRD.md, раздел 2).
Шаг плана 30 выполнен частично: здесь только С1 «новому человеку»; остальные сценарии — следующими шагами."""
import os
import re
from pathlib import Path

import pytest

expect = pytest.importorskip("playwright.sync_api", reason="нет пакета playwright").expect

C1_MAX_STEPS = 6  # docs/PRD.md, С1: Mini App — не больше 6 шагов


def _plain(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").replace(" ", " ").split())


def test_c1_new_person_debt(mini_app, tmp_path):
    """С1: «Новый долг», имя, 200 000, «Сохранить» (UZS и «Я дал» по умолчанию) — человек в «Мне должны»
    с +200 000 UZS, итог UZS вырос на 200 000 на вкладке и на главной (API), доход и расход месяца те же;
    в базе один долг и одна связанная операция выдачи. Не больше 6 шагов, ошибок нет; в конце — снимок."""
    mini_app.seed()
    page = mini_app.page
    before = mini_app.get("/api/dashboard/")
    assert mini_app.get("/api/debts/persons/Лола")["transactions"] == [], "человек С1 уже есть в засеве"

    run = mini_app.start("С1 новому человеку")
    run.press("Новый долг", page.get_by_role("button", name="Новый долг", exact=True).click)
    sheet = page.get_by_role("dialog", name="Новый долг")
    run.fill("Имя человека", lambda: sheet.get_by_label("Имя человека").fill("Лола"))
    run.fill("Сумма", lambda: sheet.get_by_label("Сумма").fill("200000"))
    run.press("Сохранить", sheet.get_by_role("button", name="✓ Сохранить").click)
    run.wait(lambda: expect(sheet).to_be_hidden())

    they = page.locator("section").filter(has=page.get_by_role("heading", name=re.compile("^Мне должны")))
    row = they.get_by_role("listitem").filter(has_text="Лола")
    run.wait(lambda: expect(row).to_be_visible())
    run.check("+200 000 UZS" in _plain(row.inner_text()), "неверный итог", "строка Лолы в «Мне должны»")
    totals = _plain(page.get_by_role("region", name="Итого по валютам").inner_text())
    run.check("+1 900 000 UZS" in totals, "неверный итог", "итог «Мне должны» UZS на вкладке")

    after = mini_app.get("/api/dashboard/")
    person = mini_app.get("/api/debts/persons/Лола")
    run.check(after["debts"]["by_currency"]["they_owe"]["UZS"]
              == before["debts"]["by_currency"]["they_owe"]["UZS"] + 200_000, "неверный итог", "итог UZS на главной")
    run.check(after["summary"] == before["summary"], "неверный итог", "доход и расход месяца")
    run.check([(d["direction"], d["amount"], d["currency"]) for d in person["debts"]] == [("they_owe", 200_000, "UZS")],
              "неверный итог", "один долг в базе")
    run.check([(t["source"], t["amount"]) for t in person["transactions"]] == [("debt_given", 200_000)],
              "неверный итог", "одна связанная операция выдачи")

    shots = Path(os.environ.get("E2E_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(shots / "c1-new-person.png"), full_page=True)

    assert len(run.steps) <= C1_MAX_STEPS, run.steps
    assert run.errors == [], run.errors
