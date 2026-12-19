"""Обвязка браузерного автотеста (tests/e2e/conftest.py): неудачный старт сервера API не оставляет ни своей базы,
ни живого процесса сервера. Браузер и сборка Mini App не нужны."""
import subprocess
import urllib.request

import pytest

from e2e import conftest as harness


def test_failed_server_start_drops_db_and_stops_server(monkeypatch):
    """Защищает от утечки: сервер не ответил на /health или завершился сам — процесс сервера дождались (returncode есть),
    база finance_test_e2e (с суффиксом прогона) удалена, ошибка дошла до теста."""
    started = []
    popen = subprocess.Popen

    def spy(*args, **kwargs):
        started.append(popen(*args, **kwargs))
        return started[-1]

    def no_answer(*args, **kwargs):
        raise OSError("нет ответа")

    monkeypatch.setattr(subprocess, "Popen", spy)
    monkeypatch.setattr(urllib.request, "urlopen", no_answer)
    monkeypatch.setattr(harness.time, "sleep", lambda seconds: None)

    # процесс может завершиться и раньше первой проверки /health — тогда ошибка «не запустился», утечки нет и так
    with pytest.raises(RuntimeError, match="/health|API не запустился"):
        with harness.backend():
            pytest.fail("сервер не должен был стартовать")

    assert len(started) == 1
    assert started[0].returncode is not None, "процесс сервера не дождались"
    assert not harness.db_exists(harness.DB_NAME), "база e2e осталась после неудачного старта"
