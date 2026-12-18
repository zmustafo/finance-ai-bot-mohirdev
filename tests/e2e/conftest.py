"""Обвязка браузерного автотеста Mini App — задел этапа 4 (docs/STAGES.md).

Своя база finance_test_e2e — помощниками tests/conftest.py, пользователь — как в scripts/seed_demo.py. API с собранным
Mini App — uvicorn подпроцессом на свободном порту, свой на каждый сценарий: лимит запросов в api/main.py считает
запросы по адресу, а порт 8000 остаётся scripts/demo_app.py. Браузер — Edge через Playwright, экран 390×844.
Скрипт Telegram подменён пустой заглушкой, а window.Telegram.WebApp с подписанным initData кладётся до загрузки
страницы; прочие внешние запросы (шрифты) отменяются — тесты не ходят в сеть. Любая ошибка страницы (pageerror)
валит тест. Нет сборки mini_app/dist или пакета playwright — тест пропускается с причиной.

Тесты e2e — обычные синхронные функции: синхронный Playwright не работает внутри цикла asyncio, а базу помощники
tests/conftest.py готовят в своём цикле в отдельном потоке.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from string import Template
from urllib.parse import parse_qs

import pytest
from sqlalchemy import insert

from conftest import _build, _create_model_tables, _drop, _run, own_db_url, sign_init_data
from db.models import User
from scenario_steps import Scenario
from scripts.seed_demo import DEMO_USER_ID

ROOT = Path(__file__).resolve().parents[2]
DIST_INDEX = ROOT / "mini_app" / "dist" / "index.html"
DB_NAME = "finance_test_e2e"
TELEGRAM_SCRIPT = "https://telegram.org/js/telegram-web-app.js"
SCREEN = {"width": 390, "height": 844}
# То, что Mini App берёт из window.Telegram.WebApp (mini_app/src), — пустые заглушки; initData — подписанный
TELEGRAM_STUB = Template("""window.Telegram = {WebApp: {
  initData: $init_data, initDataUnsafe: $init_data_unsafe, colorScheme: "dark",
  safeAreaInset: {top: 0, bottom: 0, left: 0, right: 0}, contentSafeAreaInset: {top: 0, bottom: 0, left: 0, right: 0},
  HapticFeedback: {impactOccurred() {}, notificationOccurred() {}, selectionChanged() {}},
  ready() {}, expand() {}, close() {}, onEvent() {}, offEvent() {},
}};""")


async def _fill(conn) -> None:
    """Таблицы моделей и пользователь, как в scripts/seed_demo.py: зарегистрирован, онбординг пройден —
    Mini App сразу показывает главную."""
    await _create_model_tables(conn)
    await conn.execute(insert(User).values(telegram_id=DEMO_USER_ID, first_name="Демо", lang="ru",
                                           is_registered=True, onboarding_done=True))


def _free_port() -> int:
    """Свободный порт этого компьютера от системы — не 8000 scripts/demo_app.py."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _start_server(database_url: str) -> tuple[subprocess.Popen, str]:
    """uvicorn api.main:app на свободном порту с настройками тестов и своей базой; ждёт ответа /health."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1",
                               "--port", str(port)], cwd=ROOT, env={**os.environ, "DATABASE_URL": database_url})
    for _ in range(60):
        if server.poll() is not None:
            raise RuntimeError("API не запустился: ошибка — в выводе теста")
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=1):
                return server, base
        except OSError:
            time.sleep(0.5)
    server.terminate()
    raise RuntimeError("API не ответил на /health за 30 секунд")


def telegram_stub(init_data: str) -> str:
    """Скрипт window.Telegram.WebApp для страницы: initData и пользователь из него."""
    user = json.loads(parse_qs(init_data)["user"][0])
    return TELEGRAM_STUB.substitute(init_data=json.dumps(init_data),
                                    init_data_unsafe=json.dumps({"user": user}, ensure_ascii=False))


@dataclass
class MiniApp:
    """Mini App в Edge: страница, адрес и ошибки страницы."""
    page: object
    url: str
    errors: list[str] = field(default_factory=list)

    def open_app(self) -> None:
        """«Открыть приложение из бота»: страница Mini App загружена."""
        response = self.page.goto(self.url)
        assert response is not None and response.ok, "Mini App не открылся"

    def open_debts_tab(self) -> None:
        """Вкладка «Долги» — нажатием, как у пользователя: клик ждёт, пока уйдёт заставка. Вкладка открылась, если
        экран получил ответ API долгов: разметку экрана тест не трогает — её заменит новая вёрстка."""
        with self.page.expect_response(lambda response: "/api/debts" in response.url) as debts:
            self.page.get_by_role("button", name="Долги", exact=True).click()
        assert debts.value.ok, f"API долгов ответил {debts.value.status}"

    def start(self, name: str) -> Scenario:
        """Сценарий Mini App с двумя первыми шагами: открыть приложение и вкладка «Долги»."""
        return Scenario.mini_app(name, self.open_app, self.open_debts_tab)


def _route(route, base: str) -> None:
    """Сервер теста — как есть; скрипт Telegram — пустая заглушка: WebApp уже на странице; прочее — отмена."""
    if route.request.url.startswith(base):
        route.continue_()
    elif route.request.url.startswith(TELEGRAM_SCRIPT):
        route.fulfill(status=200, content_type="application/javascript", body="")
    else:
        route.abort()


@pytest.fixture
def mini_app():
    """Mini App в Edge на своей базе и своём сервере; после теста — ни одной ошибки страницы."""
    if not DIST_INDEX.is_file():
        pytest.skip("нет сборки Mini App mini_app/dist: cd mini_app, npm ci, npm run build")
    sync_api = pytest.importorskip("playwright.sync_api",
                                   reason="нет пакета playwright: pip install -r requirements-dev.txt")
    _run(_build(DB_NAME, _fill))
    server, base = _start_server(own_db_url(DB_NAME).render_as_string(hide_password=False))
    try:
        with sync_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge")
            context = browser.new_context(viewport=SCREEN)
            context.add_init_script(telegram_stub(sign_init_data(user_id=DEMO_USER_ID)))
            context.route("**/*", lambda route: _route(route, base))
            app = MiniApp(context.new_page(), f"{base}/")
            app.page.on("pageerror", lambda error: app.errors.append(str(error)))
            yield app
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
        _run(_drop(DB_NAME))
    if app.errors:
        pytest.fail(f"ошибки страницы: {app.errors}")
