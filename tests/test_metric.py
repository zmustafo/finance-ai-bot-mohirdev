"""scripts/metric.py: таблица «сейчас / после» — строки по сценариям PRD (С1–С5, полный возврат, старые записи),
ошибки «после» из счётчика сценариев (tests/scenario_steps.py) и итога тестов без счётчика, итог ошибок по пяти
сценариям PRD, прочерк — с причиной под таблицей. Браузер и база не нужны."""
import subprocess
from types import SimpleNamespace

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


C3 = "С3 частичный возврат текстом и голосом"
C3_TEXT, C3_VOICE = (f"{metric.C3_TEST}[{case}]" for case in ("text", "voice"))
PASSED = {metric.C2_TEST: "PASSED", C3_TEXT: "PASSED", C3_VOICE: "PASSED", metric.C4_TEST: "PASSED",
          metric.OLD_TESTS + "::test_apply": "PASSED"}
GREEN = "\n".join(f"{kind} {test}" for test, kind in PASSED.items())
C5_TEST = metric.E2E + "::test_c5_tab_totals_equal_home_block"


def _pytest(summary: str, returncode: int = 0, skipped: tuple[str, ...] = (), browser=None) -> SimpleNamespace:
    """Подмена subprocess для main(): прогон как у pytest 9 — сводка -rA, пропуски свёрнуты в «SKIPPED [n] файл:строка»,
    если в команде нет --no-fold-skipped; браузерные сценарии пишут запись в файл из E2E_METRIC_FILE."""
    def run(args, env, **_):
        for name in metric.BROWSER if browser is None else browser:
            metric.record(Scenario.mini_app(name, lambda: None, lambda: None), env["E2E_METRIC_FILE"])
        lines = [summary]
        if skipped and "--no-fold-skipped" in args:
            lines += [f"SKIPPED {test} - Skipped: нет сборки Mini App" for test in skipped]
        elif skipped:
            lines.append(f"SKIPPED [{len(skipped)}] tests/e2e/conftest.py:277: нет сборки Mini App")
        return subprocess.CompletedProcess(args, returncode, "\n".join(lines) + "\n", "")
    return SimpleNamespace(run=run)


def _row(rows, name):
    return next(row for row in rows if row[0] == name)


def _after(rows, name):
    return _row(rows, name)[5]


def test_one_spoiled_then_gives_exactly_one_error(tmp_path):
    """Защищает счёт table(): порча одного «Тогда» в одном сценарии — ровно 1 ошибка «после» в его строке и в итоге.
    Напечатать такую таблицу команда не даст: красный сценарий роняет свой тест — код 1 без таблицы
    (test_command_refuses_without_green_run)."""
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


def test_c3_row_takes_text_and_voice_tests(tmp_path):
    """Защищает строку С3: «после» — итог обоих тестов с параметрами text и voice; 0 — только если прошли оба,
    иначе 1 (а не 2); оба теста названы в «Откуда»."""
    runs = _runs(tmp_path)
    clean = metric.table(runs, PASSED)
    one = metric.table(runs, {**PASSED, C3_VOICE: "FAILED"})
    both = metric.table(runs, {**PASSED, C3_TEXT: "XFAIL", C3_VOICE: "ERROR"})

    assert _after(clean, C3) == "0" and _after(clean, "Итого ошибок") == "0 из 5"
    assert _after(one, C3) == _after(both, C3) == "1"
    assert _row(clean, C3)[6].startswith(f"{C3_TEXT}; {C3_VOICE}; ")


def test_xfail_scenario_counts_as_error_and_now_comes_from_measurement(tmp_path):
    """Защищает источники: С3 со strict xfail — 1 ошибка «после»; «сейчас» — шаги PRD 9 / 6 / 6 и ошибки замера."""
    rows = metric.table(_runs(tmp_path), {**PASSED, C3_TEXT: "XFAIL"})
    text = metric.render(rows)

    assert _after(rows, C3) == "1"
    assert [_row(rows, name)[1] for name in (C1_NEW, C1_KNOWN, FULL_RETURN)] == ["9", "6", "6"]
    assert "по коду v0.9.0" in text and "прогон на 0.11.6–0.11.7, код каналов долгов равен v0.9.0" in text
    assert "у С3 и С4 — из docs/metric-before.md" in text  # у С3 и С4 шагов «сейчас» в таблице PRD нет
    assert "речь и ИИ-разбор подменены" in text


def test_test_without_result_is_not_counted_as_clean():
    """Защищает от тихого нуля: тест строки без итога в сводке pytest — в списке «нет итога», а не 0 ошибок."""
    assert metric.unreported(PASSED) == []
    assert metric.unreported({C3_TEXT: "PASSED"}) == [metric.C2_TEST, C3_VOICE, metric.C4_TEST, metric.OLD_TESTS]
    assert metric.unreported({**PASSED, C3_VOICE: "SKIPPED"}) == []  # пропуск ловит main(), а не unreported


def test_outcomes_read_pytest_summary():
    """Защищает разбор сводки pytest -rA --no-fold-skipped: пропуск виден по имени теста, а не теряется."""
    summary = ("PASSED tests/e2e/test_scenarios_miniapp.py::test_c5_tab_totals_equal_home_block\n"
               "XFAIL tests/test_scenarios.py::test_c3_partial_return_by_text - С3: ...\n"
               "SKIPPED tests/e2e/test_smoke.py::test_smoke_mini_app_opens_with_debts_tab - Skipped: нет сборки\n")
    assert metric.outcomes(summary) == {
        "tests/e2e/test_scenarios_miniapp.py::test_c5_tab_totals_equal_home_block": "PASSED",
        "tests/test_scenarios.py::test_c3_partial_return_by_text": "XFAIL",
        "tests/e2e/test_smoke.py::test_smoke_mini_app_opens_with_debts_tab": "SKIPPED"}


def test_command_prints_table_on_green_run(monkeypatch, capsys):
    """Защищает main(): зелёный прогон — код 0, строка С3 по обоим тестам и итог ошибок «5 из 5 → 0 из 5»;
    в команде pytest — оба теста С3."""
    fake, commands = _pytest(GREEN), []

    def run(args, **kwargs):
        commands.append(args)
        return fake.run(args, **kwargs)
    monkeypatch.setattr(metric, "subprocess", SimpleNamespace(run=run))

    assert metric.main() == 0
    out = capsys.readouterr().out
    assert "| Итого ошибок |  |  |  | 5 из 5 | 0 из 5 |  |" in out
    assert f"| {C3} | 2 | — | 2 | 1 | 0 |" in out
    assert C3_TEXT in commands[0] and C3_VOICE in commands[0]


def test_command_refuses_without_green_run(monkeypatch, capsys):
    """Защищает main(): упавший тест, сценарий без записи в файле результата, тест строки без итога в сводке —
    код 1, «Метрика не посчитана» и ни строки таблицы. Красный сценарий в таблицу не попадает, поэтому ошибка
    «после» в напечатанной таблице бывает только у strict xfail."""
    refusals = {
        "тест упал": _pytest(f"{GREEN}\nFAILED {C5_TEST} - AssertionError", returncode=1),
        "нет записи сценария": _pytest(GREEN, browser=()),
        "нет итога теста": _pytest(GREEN.replace(f"PASSED {metric.OLD_TESTS}::test_apply", "")),
    }
    for case, fake in refusals.items():
        monkeypatch.setattr(metric, "subprocess", fake)
        assert metric.main() == 1, case
        printed = capsys.readouterr()
        assert printed.out == "" and "Метрика не посчитана" in printed.err, case


def test_skipped_non_browser_test_refuses(monkeypatch, capsys):
    """Защищает от тихого нуля: небраузерный тест строки (С2) пропущен, а pytest вернул 0 — команда отказывает
    и называет тест. Без отказа пропуск дал бы в строке С2 ноль ошибок «после»: SKIPPED — не XFAIL, FAILED и ERROR."""
    green_without_c2 = GREEN.replace(f"PASSED {metric.C2_TEST}\n", "")
    monkeypatch.setattr(metric, "subprocess", _pytest(green_without_c2, skipped=(metric.C2_TEST,)))

    assert metric.main() == 1
    printed = capsys.readouterr()
    assert printed.out == "" and f"пропущены: ['{metric.C2_TEST}']" in printed.err


def test_skipped_test_is_named_in_refusal(monkeypatch, capsys):
    """Защищает отказ при пропуске: pytest 9 сворачивает пропуски в «SKIPPED [n] файл:строка», и имя теста терялось —
    команда просит сводку без свёртки и называет пропущенный тест; код 1, таблицы нет."""
    browser = [name for name in metric.BROWSER if name != "С5 итоги вкладки и главной"]
    monkeypatch.setattr(metric, "subprocess", _pytest(GREEN, skipped=(C5_TEST,), browser=browser))

    assert metric.main() == 1
    printed = capsys.readouterr()
    assert printed.out == "" and f"пропущены: ['{C5_TEST}']" in printed.err
