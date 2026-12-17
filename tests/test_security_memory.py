"""Память IDS и лимита запросов ограничена: старые записи удаляются, размер не растёт без конца."""
import logging
from types import SimpleNamespace

import pytest

from api import main as api_main
from core.security import ids as IDS


@pytest.fixture
def clock(monkeypatch):
    """Подменяет часы IDS и лимита запросов: тест сам двигает время."""
    now = SimpleNamespace(value=1_000_000.0)
    fake_time = SimpleNamespace(time=lambda: now.value)
    monkeypatch.setattr(IDS, "time", fake_time)
    monkeypatch.setattr(api_main, "time", fake_time)
    return now


def test_records_older_than_their_window_are_removed(clock):
    """Защищает: запись об адресе удаляется после её окна, даже если адрес больше не приходит."""
    IDS.record_auth_failure("198.51.100.1")
    IDS.record_scan_hit("198.51.100.2", "/api/x")
    IDS._block_ip("198.51.100.3", "test", 10)
    api_main._is_rate_limited("198.51.100.4", "/api/x")

    clock.value += 3600
    IDS.record_scan_hit("198.51.100.9", "/api/x")
    api_main._is_rate_limited("198.51.100.9", "/api/x")

    assert "198.51.100.1" not in IDS._auth_failures
    assert "198.51.100.2" not in IDS._scan_hits
    assert "198.51.100.3" not in IDS._blocked_ips
    assert not any(key.startswith("198.51.100.4:") for key in api_main._rate_store)


def test_stores_do_not_grow_with_every_new_address(clock, caplog):
    """Защищает: при потоке новых адресов число записей в словарях IDS и лимита держится в пределе."""
    caplog.set_level(logging.ERROR, logger="core.security.ids")
    stores = {
        "auth": (IDS._auth_failures, IDS.record_auth_failure),
        "scan": (IDS._scan_hits, lambda ip: IDS.record_scan_hit(ip, "/api/x")),
        "blocks": (IDS._blocked_ips, lambda ip: IDS._block_ip(ip, "test", 900)),
        "rate": (api_main._rate_store, lambda ip: api_main._is_rate_limited(ip, "/api/x")),
    }
    for name, (store, add) in stores.items():
        sizes = []
        for batch in range(2):
            for i in range(12_000):
                add(f"addr-{batch}-{i}")
            sizes.append(len(store))
        assert sizes[1] == sizes[0], name
