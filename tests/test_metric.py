"""scripts/metric.py: таблица «сейчас / после» — строки по сценариям PRD (С1–С5, полный возврат, старые записи),
ошибки «после» из счётчика сценариев (tests/scenario_steps.py) и итога тестов без счётчика, итог ошибок по пяти
сценариям PRD, прочерк — с причиной под таблицей. Браузер и база не нужны."""
from scenario_steps import Scenario
from scripts import metric

C1_NEW, C1_KNOWN, C2, C4 = ("С1 новому человеку", "С1 знакомому через «＋»", "С2 взять в долг 50 $",
                            "С4 долг голосом в боте — тот же долг в Mini App")
C5, FULL_RETURN = "С5 итоги вкладки и главной", "Полный возврат"


def _runs(tmp_path, *spoil: str):
    """Браузерные сценарии через счётчик и файл результата; в сценариях spoil одно «Тогда» не выполнено."""
    path = tmp_path / "scenarios.jsonl"
    for name in metric.BROWSER:
        run = Scenario.mini_app(name, lambda: None, lambda: None)
        run.check(name not in spoil, "неверный итог", "итог после действия")
        metric.record(run, str(path))
    return metric.read_records(path)


PASSED = {metric.C2_TEST: "PASSED", metric.C3_TEST: "PASSED", metric.C4_TEST: "PASSED",
          metric.OLD_TESTS + "::test_apply": "PASSED"}


def _row(rows, name):
    return next(row for row in rows if row[0] == name)


def _after(rows, name):
    return _row(rows, name)[5]


def test_one_spoiled_then_gives_exactly_one_error(tmp_path):
    """Защищает счёт: порча одного «Тогда» в одном сценарии — ровно 1 ошибка «после» в его строке и в итоге."""
    (tmp_path / "clean").mkdir()
    clean = metric.table(_runs(tmp_path / "clean"), PASSED)
    spoiled = metric.table(_runs(tmp_path, C5), PASSED)

    assert _after(clean, "Итого ошибок") == "0 из 5"
    assert _after(spoiled, C5) == "1"
    assert _after(spoiled, "Итого ошибок") == "1 из 5"
    assert [_after(spoiled, name) for name in metric.BROWSER] == ["0", "0", "1", "0"]


def test_c2_and_c4_rows_come_from_scenario_tests(tmp_path):
    """Защищает строки С2 и С4: «после» — итог теста tests/test_scenarios.py, его имя — в «Откуда»; «сейчас» —
    ошибка из docs/metric-before.md, у С4 шаги и цель PRD — 4."""
    rows = metric.table(_runs(tmp_path), {**PASSED, metric.C4_TEST: "XFAIL"})

    c2, c4 = _row(rows, C2), _row(rows, C4)
    assert (c2[4], c2[5]) == ("1", "0") and c2[6].startswith("tests/test_scenarios.py::test_c2_take_50_usd")
    assert (c4[1], c4[3], c4[4], c4[5]) == ("4", "4", "1", "1")
    assert c4[6].startswith("tests/test_scenarios.py::test_c4_voice_debt_visible_in_mini_app")


def test_total_errors_count_five_prd_scenarios(tmp_path):
    """Защищает итог по PRD: «сейчас» — 5 из 5, как в docs/metric-before.md; С1 с ошибками в двух своих строках —
    одна ошибка; ошибка «Полного возврата» видна в его строке, но в итог пяти сценариев не входит."""
    (tmp_path / "c1").mkdir()
    (tmp_path / "full").mkdir()
    both_c1 = metric.table(_runs(tmp_path / "c1", C1_NEW, C1_KNOWN), PASSED)
    full = metric.table(_runs(tmp_path / "full", FULL_RETURN), PASSED)

    assert _row(both_c1, "Итого ошибок")[4:6] == ["5 из 5", "1 из 5"]
    assert _after(full, FULL_RETURN) == "1"
    assert _row(full, "Итого ошибок")[4:6] == ["5 из 5", "0 из 5"]


def test_every_dash_has_its_reason_under_table(tmp_path):
    """Защищает прочерки: у каждой строки с «—» в шагах, цели или ошибках — причина под таблицей, и только у них."""
    rows = metric.table(_runs(tmp_path), PASSED)
    text = metric.render(rows)

    dashed = {row[0] for row in rows[:-1] if "—" in row[1:6]}
    explained = {line[2:].split(": ", 1)[0] for line in text.splitlines() if line.startswith("- ")}
    assert {C1_KNOWN, C2, C4, FULL_RETURN} <= dashed
    assert dashed == explained


def test_xfail_scenario_counts_as_error_and_now_comes_from_measurement(tmp_path):
    """Защищает источники: С3 со strict xfail — 1 ошибка «после»; «сейчас» — шаги PRD 9 / 6 / 6 и ошибки замера."""
    rows = metric.table(_runs(tmp_path), {**PASSED, metric.C3_TEST: "XFAIL"})
    text = metric.render(rows)

    assert _after(rows, "С3 частичный возврат текстом") == "1"
    assert [_row(rows, name)[1] for name in (C1_NEW, C1_KNOWN, FULL_RETURN)] == ["9", "6", "6"]
    assert "по коду v0.9.0" in text and "прогон на 0.11.6–0.11.7, код каналов долгов равен v0.9.0" in text
    assert "речь и ИИ-разбор подменены" in text


def test_test_without_result_is_not_counted_as_clean():
    """Защищает от тихого нуля: тест строки без итога в сводке pytest — в списке «нет итога», а не 0 ошибок."""
    assert metric.unreported(PASSED) == []
    assert metric.unreported({metric.C3_TEST: "PASSED"}) == [metric.C2_TEST, metric.C4_TEST, metric.OLD_TESTS]


def test_outcomes_read_pytest_summary():
    """Защищает разбор сводки pytest -rA: пропуск виден, а не теряется."""
    summary = ("PASSED tests/e2e/test_scenarios_miniapp.py::test_c5_tab_totals_equal_home_block\n"
               "XFAIL tests/test_scenarios.py::test_c3_partial_return_by_text - С3: ...\n")
    assert metric.outcomes(summary) == {
        "tests/e2e/test_scenarios_miniapp.py::test_c5_tab_totals_equal_home_block": "PASSED",
        "tests/test_scenarios.py::test_c3_partial_return_by_text": "XFAIL"}
