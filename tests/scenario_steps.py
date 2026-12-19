"""Счётчик шагов и ошибок сценариев — задел этапа 4 (docs/STAGES.md); определения — docs/PRD.md, раздел 2.

Шаг — нажатие, отправленное боту сообщение или заполненное поле; поле — один шаг, даже если значение правили.
Служебное ожидание (ответ сервера, загрузка экрана) — не шаг. Сценарий Mini App начинается с двух шагов:
«Открыть приложение из бота» и вкладка «Долги». Ошибка — неверный или пропавший итог, падение или тупик:
невыполненная проверка итога — одна ошибка с названием вида, сценарий и счёт шагов идут дальше.
Тест — tests/test_scenario_steps.py.
"""
from typing import Callable, TypeVar

Result = TypeVar("Result")

ERROR_KINDS = ("неверный итог", "пропавший итог", "падение", "тупик")
MINI_APP_START = ("Открыть приложение из бота", "вкладка «Долги»")


class Scenario:
    """Обёртка сценария: действие выполняет переданная функция, обёртка считает шаги и ошибки."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.steps: list[str] = []
        self.errors: list[tuple[str, str]] = []  # (вид ошибки, что проверяли)
        self._filled: set[str] = set()

    @classmethod
    def mini_app(cls, name: str, open_app: Callable[[], object], debts_tab: Callable[[], object]) -> "Scenario":
        """Сценарий Mini App: первые два шага — открыть приложение и вкладка «Долги»."""
        scenario = cls(name)
        for step, action in zip(MINI_APP_START, (open_app, debts_tab)):
            scenario.press(step, action)
        return scenario

    def press(self, button: str, action: Callable[[], Result]) -> Result:
        """Нажатие — один шаг."""
        self.steps.append(button)
        return action()

    def send(self, message: str, action: Callable[[], Result]) -> Result:
        """Отправленное боту сообщение — один шаг."""
        self.steps.append(message)
        return action()

    def fill(self, field: str, action: Callable[[], Result]) -> Result:
        """Заполнение поля — один шаг на поле: правка уже заполненного поля шагом не считается."""
        if field not in self._filled:
            self._filled.add(field)
            self.steps.append(field)
        return action()

    def wait(self, action: Callable[[], Result]) -> Result:
        """Служебное ожидание — не шаг."""
        return action()

    def check(self, ok: bool, kind: str, what: str) -> bool:
        """Проверка итога: не выполнена — одна ошибка вида kind; сценарий и счёт шагов идут дальше."""
        if kind not in ERROR_KINDS:
            raise ValueError(f"вид ошибки — один из {', '.join(ERROR_KINDS)}, а не {kind!r}")
        if not ok:
            self.errors.append((kind, what))
        return ok
