"""Счётчик шагов и ошибок сценариев (tests/scenario_steps.py) — без браузера и без базы."""
import pytest

from scenario_steps import MINI_APP_START, Scenario


def test_field_filled_twice_is_one_step():
    """Защищает определение шага: поле — один шаг, даже если значение правили; каждое заполнение выполняется."""
    done = []
    run = Scenario("С1")
    run.fill("Сумма", lambda: done.append("200 000"))
    run.fill("Сумма", lambda: done.append("250 000"))
    run.fill("Имя", lambda: done.append("Сардор"))

    assert run.steps == ["Сумма", "Имя"]
    assert done == ["200 000", "250 000", "Сардор"]


def test_mini_app_scenario_starts_with_two_steps():
    """Защищает начало сценария Mini App (PRD.md, раздел 2): «Открыть приложение из бота» и вкладка «Долги» —
    два шага, оба действия выполнены по порядку."""
    done = []
    run = Scenario.mini_app("С1", lambda: done.append("открыть"), lambda: done.append("Долги"))

    assert run.steps == list(MINI_APP_START) and len(run.steps) == 2
    assert done == ["открыть", "Долги"]


def test_press_and_bot_message_are_one_step_each():
    """Защищает определение шага: нажатие и отправленное боту сообщение — по одному шагу; итог действия
    возвращается сценарию."""
    run = Scenario("С3")

    assert run.send("Сардор вернул 50 000", lambda: "карточка") == "карточка"
    assert run.press("✅ Записать", lambda: "записано") == "записано"
    assert run.steps == ["Сардор вернул 50 000", "✅ Записать"]


def test_failed_check_is_one_error_and_steps_go_on():
    """Защищает подсчёт ошибок: невыполненная проверка итога — одна ошибка с названием вида, шаги после неё
    считаются; выполненная — без ошибки; вид не из определения — отказ, а не новая ошибка."""
    run = Scenario("С4")
    run.send("Дал Жасуру 300 000", lambda: None)

    assert run.check(False, "неверный итог", "итог вкладки «Долги»") is False
    run.press("📱 Открыть приложение", lambda: None)
    assert run.check(True, "пропавший итог", "Жасур в списке") is True

    assert run.errors == [("неверный итог", "итог вкладки «Долги»")]
    assert len(run.steps) == 2
    with pytest.raises(ValueError, match="вид ошибки"):
        run.check(False, "ошибка", "вид не назван")
    assert len(run.errors) == 1


def test_service_waits_are_not_steps():
    """Защищает определение шага: служебное ожидание — не шаг, но выполняется."""
    done = []
    run = Scenario("С2")
    run.wait(lambda: done.append("ответ сервера"))
    run.wait(lambda: done.append("экран загружен"))

    assert run.steps == []
    assert done == ["ответ сервера", "экран загружен"]
