"""Метрика пилота «сейчас / после» одной командой (docs/PRD.md, раздел 2; F7):

    python scripts/metric.py        # с FINANCE_TEST_DB_SUFFIX, как у всех тестов

Скрипт сам запускает pytest: браузерные сценарии tests/e2e/test_scenarios_miniapp.py (нужна сборка mini_app/dist),
С2, С3 и С4 — tests/test_scenarios.py, «Старые записи» — tests/test_migrate_old_debts.py. Браузерные сценарии пишут
шаги и ошибки счётчика (tests/scenario_steps.py) в файл результата (переменная E2E_METRIC_FILE, функция record);
у тестов без счётчика ошибка «после» — их итог XFAIL, FAILED или ERROR. «Сейчас» — шаги по коду v0.9.0 из PRD
(у С3 и С4 — из docs/metric-before.md) и ошибки прогона docs/metric-before.md. Итог ошибок — по пяти сценариям
PRD С1–С5. Тест упал или пропущен, сценария нет в файле результата или теста нет в сводке pytest — код выхода 1,
таблица не печатается.
Тест — tests/test_metric.py.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
E2E = "tests/e2e/test_scenarios_miniapp.py"
C2_TEST = "tests/test_scenarios.py::test_c2_take_50_usd"
C3_TEST = "tests/test_scenarios.py::test_c3_partial_return_by_text"
C3_TESTS = tuple(f"{C3_TEST}[{case}]" for case in ("text", "voice"))  # тест С3 с параметрами: текст и голос
C4_TEST = "tests/test_scenarios.py::test_c4_voice_debt_visible_in_mini_app"
OLD_TESTS = "tests/test_migrate_old_debts.py"
NOW_STEPS = "шаги — по коду v0.9.0, у С3 и С4 — из docs/metric-before.md"  # у них в таблице PRD шагов «сейчас» нет
NOW_ERRORS = "ошибки — прогон на 0.11.6–0.11.7, код каналов долгов равен v0.9.0 (docs/metric-before.md)"
PRD_SCENARIOS = ("С1", "С2", "С3", "С4", "С5")
NO_COUNTER = "тест шагов не считает: бот в нём — вызовы обработчиков, Mini App — запросы API"
ONLY_C1_C5 = "замер «сейчас» прогонял только сценарии С1–С5"


class Row(NamedTuple):
    """Строка таблицы. scenario — сценарий PRD, по которому считается итог (None — строка в итог не входит);
    source — E2E (браузер через счётчик шагов), тест без счётчика или кортеж таких тестов; now_steps, now_errors, goal — «сейчас»
    и цель PRD, None — прочерк; why — причина прочерков, печатается под таблицей; stub — что в тесте подменено."""
    scenario: str | None
    source: str | tuple[str, ...]
    now_steps: int | None
    now_errors: int | None
    goal: int | None
    why: str = ""
    stub: str = ""


ROWS = {
    "С1 новому человеку": Row("С1", E2E, 9, 1, 6),
    "С1 знакомому через «＋»": Row("С1", E2E, 6, None, 5, "ошибки «сейчас» — замер прогонял С1 только новому человеку"),
    "С2 взять в долг 50 $": Row(
        "С2", C2_TEST, None, 1, None, "шаги и цель — в PRD у С2 цель без счёта шагов: итог в долларах отдельно "
        "(в замере «сейчас» бот — 2 шага, в Mini App — тупик); " + NO_COUNTER, "ИИ-разбор подменён"),
    "С3 частичный возврат текстом и голосом": Row("С3", C3_TESTS, 2, 1, 2, "шаги «после» — " + NO_COUNTER,
                                                 "ИИ-разбор подменён"),
    "С4 долг голосом в боте — тот же долг в Mini App": Row(
        "С4", C4_TEST, 4, 1, 4, "шаги «после» — " + NO_COUNTER, "речь и ИИ-разбор подменены"),
    "С5 итоги вкладки и главной": Row("С5", E2E, 2, 1, 2),
    "Полный возврат": Row(None, E2E, 6, None, 4, "ошибки «сейчас» — " + ONLY_C1_C5),
    "Старые записи": Row(None, OLD_TESTS, None, None, None, "шаги и цель — старые записи переносит скрипт, шагов "
                         "пользователя нет; ошибки «сейчас» — " + ONLY_C1_C5),
}
BAD = ("XFAIL", "FAILED", "ERROR")


def _tests(row: Row) -> tuple[str, ...]:
    return (row.source,) if isinstance(row.source, str) else row.source


BROWSER = [name for name, row in ROWS.items() if row.source == E2E]
TESTS = [test for row in ROWS.values() if row.source != E2E for test in _tests(row)]
OUTCOME = re.compile(r"^(PASSED|FAILED|XFAIL|XPASS|SKIPPED|ERROR) (\S+)", re.M)


def record(run, path: str | None = None) -> None:
    """Шаги и ошибки сценария — строкой JSON в файл результата (E2E_METRIC_FILE); без файла — ничего."""
    path = path or os.environ.get("E2E_METRIC_FILE")
    if path:
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps({"name": run.name, "steps": len(run.steps), "errors": run.errors},
                                 ensure_ascii=False) + "\n")


def read_records(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    return {row["name"]: row for row in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if row}


def outcomes(pytest_output: str) -> dict[str, str]:
    """Итог каждого теста по сводке pytest -rA: {путь::имя: PASSED | XFAIL | …}."""
    return {test: kind for kind, test in OUTCOME.findall(pytest_output)}


def _cell(value) -> str:
    return "—" if value is None else str(value)


def _of(test: str, results: dict[str, str]) -> list[str]:
    """Итоги тестов строки: сам тест или все тесты его файла."""
    return [kind for key, kind in results.items() if key == test or key.startswith(test + "::")]


def unreported(results: dict[str, str]) -> list[str]:
    """Тесты строк без счётчика, которых нет в сводке pytest: такую строку нельзя считать чистой."""
    return [test for test in TESTS if not _of(test, results)]


def table(records: dict[str, dict], results: dict[str, str]) -> list[list[str]]:
    """Строки таблицы: сценарий, шаги сейчас / после / цель, ошибки сейчас / после, откуда. Ошибки «после» —
    число невыполненных проверок счётчика; у строки без счётчика — 1, если хоть один её тест с итогом XFAIL,
    FAILED или ERROR, иначе 0.
    Итог — сколько сценариев PRD С1–С5 с ошибкой хотя бы в одной своей строке. main() печатает таблицу только
    у зелёного прогона: красный сценарий или упавший тест — код 1, поэтому ошибка «после» в напечатанной таблице
    бывает только у strict xfail."""
    rows, now_bad, after_bad = [], set(), set()
    for name, row in ROWS.items():
        if row.source == E2E:
            steps, after, where = str(records[name]["steps"]), len(records[name]["errors"]), f"браузер: {E2E}"
        else:
            steps = "—"
            after = int(any(kind in BAD for test in _tests(row) for kind in _of(test, results)))
            where = "; ".join(filter(None, (*_tests(row), row.stub)))
        rows.append([name, _cell(row.now_steps), steps, _cell(row.goal), _cell(row.now_errors), str(after), where])
        if row.scenario and row.now_errors:
            now_bad.add(row.scenario)
        if row.scenario and after:
            after_bad.add(row.scenario)
    total = len(PRD_SCENARIOS)
    rows.append(["Итого ошибок", "", "", "", f"{len(now_bad)} из {total}", f"{len(after_bad)} из {total}", ""])
    return rows


def render(rows: list[list[str]]) -> str:
    head = ["Сценарий", "Шаги сейчас", "Шаги после", "Цель", "Ошибки сейчас", "Ошибки после", "Откуда «после»"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    outside = " и ".join(f"«{name}»" for name, row in ROWS.items() if not row.scenario)
    notes = [f"«Сейчас»: {NOW_STEPS}; {NOW_ERRORS}. Цель — docs/PRD.md, раздел 2.",
             "Итого ошибок — по пяти сценариям PRD С1–С5: сценарий с ошибкой хотя бы в одной своей строке "
             f"считается один раз; {outside} в итог не входят.",
             "Прочерк — значения нет:"]
    notes += [f"- {name}: {row.why}." for name, row in ROWS.items() if row.why]
    return "\n".join(lines + [""] + notes)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        result_file = Path(tmp) / "scenarios.jsonl"
        # --no-fold-skipped: pytest 9 сворачивает пропуски в «SKIPPED [n] файл:строка», и имя теста терялось бы
        done = subprocess.run([sys.executable, "-m", "pytest", E2E, *TESTS, "-q", "-rA", "--no-fold-skipped",
                               "-p", "no:cacheprovider"],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env={**os.environ, "E2E_METRIC_FILE": str(result_file), "PYTHONUTF8": "1"})
        records = read_records(result_file)
    results = outcomes(done.stdout)
    missing = [name for name in BROWSER if name not in records]
    skipped = [test for test, kind in results.items() if kind == "SKIPPED"]
    absent = unreported(results)
    if done.returncode != 0 or missing or skipped or absent:
        print(done.stdout[-3000:], done.stderr[-2000:], sep="\n", file=sys.stderr)
        print(f"Метрика не посчитана: pytest вернул {done.returncode}, нет сценариев: {missing or 'нет'}, "
              f"пропущены: {skipped or 'нет'}, нет итога тестов: {absent or 'нет'}", file=sys.stderr)
        return 1
    print(render(table(records, results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
