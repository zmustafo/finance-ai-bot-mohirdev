"""Метрика пилота «сейчас / после» одной командой (docs/PRD.md, раздел 2; F7):

    python scripts/metric.py        # с FINANCE_TEST_DB_SUFFIX, как у всех тестов

Скрипт сам запускает pytest: браузерные сценарии tests/e2e/test_scenarios_miniapp.py (нужна сборка mini_app/dist),
С3 — tests/test_scenarios.py::test_c3_partial_return_by_text, «Старые записи» — tests/test_migrate_old_debts.py.
Сценарии пишут шаги и ошибки счётчика (tests/scenario_steps.py) в файл результата (переменная E2E_METRIC_FILE,
функция record). «Сейчас» — шаги по коду v0.9.0 из PRD и ошибки прогона docs/metric-before.md. Тест упал или
сценарий пропущен — код выхода 1, таблица не печатается. Тест — tests/test_metric.py.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E2E = "tests/e2e/test_scenarios_miniapp.py"
C3_TEST = "tests/test_scenarios.py::test_c3_partial_return_by_text"
OLD_TESTS = "tests/test_migrate_old_debts.py"
NOW_STEPS = "шаги — по коду v0.9.0"
NOW_ERRORS = "ошибки — прогон на 0.11.6–0.11.7, код каналов долгов равен v0.9.0 (docs/metric-before.md)"
STUBBED = "речь и ИИ-разбор подменены"
# Браузерные сценарии: имя в счётчике → (шаги сейчас, ошибки сейчас, цель по шагам); None — замера «сейчас» нет
BROWSER = {
    "С1 новому человеку": (9, 1, 6),
    "С1 знакомому через «＋»": (6, None, 5),
    "Полный возврат": (6, None, 4),
    "С5 итоги вкладки и главной": (2, 1, 2),
}
# Тесты без счётчика шагов: строка таблицы → (тест, шаги сейчас, ошибки сейчас, цель по шагам)
OTHER = {
    "С3 частичный возврат текстом": (C3_TEST, 2, 1, 2),
    "Старые записи": (OLD_TESTS, None, None, None),
}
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


def table(records: dict[str, dict], results: dict[str, str]) -> list[list[str]]:
    """Строки таблицы: сценарий, шаги сейчас / после / цель, ошибки сейчас / после, откуда. Ошибки «после» —
    число невыполненных проверок счётчика; у тестов без счётчика: XFAIL или FAILED — 1 на тест."""
    rows, now_total, after_total = [], 0, 0
    for name, (now_steps, now_errors, goal) in BROWSER.items():
        run = records[name]
        after = len(run["errors"])
        rows.append([name, _cell(now_steps), str(run["steps"]), str(goal), _cell(now_errors), str(after),
                     f"браузер: {E2E}"])
        now_total, after_total = now_total + (now_errors or 0), after_total + after
    for name, (test, now_steps, now_errors, goal) in OTHER.items():
        mine = [kind for key, kind in results.items() if key == test or key.startswith(test + "::")]
        after = sum(kind in ("XFAIL", "FAILED", "ERROR") for kind in mine)
        rows.append([name, _cell(now_steps), "—", _cell(goal), _cell(now_errors), str(after), f"{test}; {STUBBED}"])
        now_total, after_total = now_total + (now_errors or 0), after_total + after
    rows.append(["Итого ошибок", "", "", "", str(now_total), str(after_total), ""])
    return rows


def render(rows: list[list[str]]) -> str:
    head = ["Сценарий", "Шаги сейчас", "Шаги после", "Цель", "Ошибки сейчас", "Ошибки после", "Откуда «после»"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines + ["", f"«Сейчас»: {NOW_STEPS}; {NOW_ERRORS}. Цель — docs/PRD.md, раздел 2."])


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        result_file = Path(tmp) / "scenarios.jsonl"
        done = subprocess.run([sys.executable, "-m", "pytest", E2E, C3_TEST, OLD_TESTS, "-q", "-rA",
                               "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              env={**os.environ, "E2E_METRIC_FILE": str(result_file), "PYTHONUTF8": "1"})
        records = read_records(result_file)
    results = outcomes(done.stdout)
    missing = [name for name in BROWSER if name not in records]
    skipped = [test for test, kind in results.items() if kind == "SKIPPED"]
    if done.returncode != 0 or missing or skipped:
        print(done.stdout[-3000:], done.stderr[-2000:], sep="\n", file=sys.stderr)
        print(f"Метрика не посчитана: pytest вернул {done.returncode}, нет сценариев: {missing or 'нет'}, "
              f"пропущены: {skipped or 'нет'}", file=sys.stderr)
        return 1
    print(render(table(records, results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
