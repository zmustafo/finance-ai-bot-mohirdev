"""scripts/metric.py: таблица «сейчас / после» считает ошибки «после» из счётчика сценариев (tests/scenario_steps.py)
и итога тестов без счётчика. Браузер и база не нужны."""
from scenario_steps import Scenario
from scripts import metric


def _runs(tmp_path, spoil: str | None = None):
    """Четыре браузерных сценария через счётчик и файл результата; в сценарии spoil одно «Тогда» не выполнено."""
    path = tmp_path / "scenarios.jsonl"
    for name in metric.BROWSER:
        run = Scenario.mini_app(name, lambda: None, lambda: None)
        run.check(name != spoil, "неверный итог", "итог после действия")
        metric.record(run, str(path))
    return metric.read_records(path)


PASSED = {metric.C3_TEST: "PASSED", metric.OLD_TESTS + "::test_apply": "PASSED"}


def _after(rows, name):
    return next(row for row in rows if row[0] == name)[5]


def test_one_spoiled_then_gives_exactly_one_error(tmp_path):
    """Защищает счёт: порча одного «Тогда» в одном сценарии — ровно 1 ошибка «после» в его строке и в итоге."""
    (tmp_path / "clean").mkdir()
    clean = metric.table(_runs(tmp_path / "clean"), PASSED)
    spoiled = metric.table(_runs(tmp_path, spoil="Полный возврат"), PASSED)

    assert _after(clean, "Итого ошибок") == "0"
    assert _after(spoiled, "Полный возврат") == "1"
    assert _after(spoiled, "Итого ошибок") == "1"
    assert [_after(spoiled, name) for name in metric.BROWSER] == ["0", "0", "1", "0"]


def test_xfail_scenario_counts_as_error_and_now_comes_from_measurement(tmp_path):
    """Защищает источники: С3 со strict xfail — 1 ошибка «после»; «сейчас» — шаги PRD 9 / 6 / 6 и ошибки замера."""
    rows = metric.table(_runs(tmp_path), {**PASSED, metric.C3_TEST: "XFAIL"})
    text = metric.render(rows)

    assert _after(rows, "С3 частичный возврат текстом") == "1"
    assert [row[1] for row in rows[:3]] == ["9", "6", "6"]
    assert "по коду v0.9.0" in text and "прогон на 0.11.6–0.11.7, код каналов долгов равен v0.9.0" in text
    assert "речь и ИИ-разбор подменены" in text


def test_outcomes_read_pytest_summary():
    """Защищает разбор сводки pytest -rA: пропуск виден, а не теряется."""
    summary = ("PASSED tests/e2e/test_scenarios_miniapp.py::test_c5_tab_totals_equal_home_block\n"
               "XFAIL tests/test_scenarios.py::test_c3_partial_return_by_text - С3: ...\n")
    assert metric.outcomes(summary) == {
        "tests/e2e/test_scenarios_miniapp.py::test_c5_tab_totals_equal_home_block": "PASSED",
        "tests/test_scenarios.py::test_c3_partial_return_by_text": "XFAIL"}
