"""Обвязка браузерного автотеста Mini App — задел этапа 4 (docs/STAGES.md).

Своя база finance_test_e2e — помощниками tests/conftest.py, пользователь — как в scripts/seed_demo.py. API с собранным
Mini App — uvicorn подпроцессом на свободном порту, свой на каждый сценарий: лимит запросов в api/main.py считает
запросы по адресу, а порт 8000 остаётся scripts/demo_app.py. Браузер — Edge через Playwright, экран 390×844.
Скрипт Telegram подменён пустой заглушкой, а window.Telegram.WebApp с подписанным initData кладётся до загрузки
страницы; прочие внешние запросы (шрифты) отменяются — тесты не ходят в сеть. Любая ошибка страницы (pageerror)
или консоли валит тест; строка браузера об ответе с кодом ≥ 400 — только если тест этот код не ждал (expect_status).
Часовой пояс браузера — Asia/Tashkent, как today_tashkent() сервиса: метки срока не съезжают у полуночи.
Нет сборки mini_app/dist или пакета playwright — тест пропускается с причиной. База и сервер убираются на любом
пути, и при неудачном старте (backend; тест — tests/e2e/test_harness.py).

Тесты e2e — обычные синхронные функции: синхронный Playwright не работает внутри цикла asyncio, а базу помощники
tests/conftest.py готовят в своём цикле в отдельном потоке.
"""
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, quote

import pytest
import asyncpg
from sqlalchemy import insert

from conftest import _build, _create_model_tables, _drop, _run, own_db_url, server_url, sign_init_data
from db.models import User
from scenario_steps import Scenario
from scripts.seed_demo import DEMO_USER_ID, seed

ROOT = Path(__file__).resolve().parents[2]
DIST_INDEX = ROOT / "mini_app" / "dist" / "index.html"
DB_NAME = "finance_test_e2e"
TELEGRAM_SCRIPT = "https://telegram.org/js/telegram-web-app.js"
SCREEN = {"width": 390, "height": 844}
TIMEZONE = "Asia/Tashkent"  # как today_tashkent() сервиса: «срок сегодня» на экране и в базе — один день
# строка браузера на ответ API с кодом ≥ 400; разрешена, только если тест этот код ждёт
HTTP_FAIL_LINE = re.compile(r"Failed to load resource: the server responded with a status of (\d+)")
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


def _stop(server: subprocess.Popen) -> None:
    """Процесс сервера завершён и дождан: terminate, а не ответил за 10 секунд — kill."""
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()


def _start_server(database_url: str) -> tuple[subprocess.Popen, str]:
    """uvicorn api.main:app на свободном порту с настройками тестов и своей базой; ждёт ответа /health.
    Не дождался — процесс сервера завершён до того, как ошибка уйдёт выше."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1",
                               "--port", str(port)], cwd=ROOT, env={**os.environ, "DATABASE_URL": database_url})
    try:
        for _ in range(60):
            if server.poll() is not None:
                raise RuntimeError("API не запустился: ошибка — в выводе теста")
            try:
                with urllib.request.urlopen(f"{base}/health", timeout=1):
                    return server, base
            except OSError:
                time.sleep(0.5)
        raise RuntimeError("API не ответил на /health за 30 секунд")
    except BaseException:
        _stop(server)
        raise


def _ask(coro):
    """Корутина в своём цикле в отдельном потоке, как _run из tests/conftest.py, но с результатом."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


async def _db_exists(database: str) -> bool:
    url = server_url()
    conn = await asyncpg.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                                 database=url.database)
    try:
        return bool(await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", database))
    finally:
        await conn.close()


def db_exists(name: str) -> bool:
    """Есть ли своя тестовая база name (с суффиксом прогона) на сервере тестов."""
    return _ask(_db_exists(own_db_url(name).database))


@contextmanager
def backend():
    """Своя база и свой сервер API на время теста: (адрес сервера, адрес базы). Убираются на любом пути —
    и когда база не создалась или сервер не стартовал."""
    db_url = own_db_url(DB_NAME).render_as_string(hide_password=False)
    try:
        _run(_build(DB_NAME, _fill))
        server, base = _start_server(db_url)
        try:
            yield base, db_url
        finally:
            _stop(server)
    finally:
        _run(_drop(DB_NAME))


def telegram_stub(init_data: str) -> str:
    """Скрипт window.Telegram.WebApp для страницы: initData и пользователь из него."""
    user = json.loads(parse_qs(init_data)["user"][0])
    return TELEGRAM_STUB.substitute(init_data=json.dumps(init_data),
                                    init_data_unsafe=json.dumps({"user": user}, ensure_ascii=False))


@dataclass
class MiniApp:
    """Mini App в Edge: страница, адрес, ошибки страницы и консоли; API и база теста."""
    page: object
    url: str
    db_url: str = ""
    init_data: str = ""
    errors: list[str] = field(default_factory=list)
    expected_statuses: set[int] = field(default_factory=set)

    def open_app(self) -> None:
        """«Открыть приложение из бота»: страница Mini App загружена."""
        response = self.page.goto(self.url)
        assert response is not None and response.ok, "Mini App не открылся"

    def open_debts_tab(self) -> None:
        """Вкладка «Долги» — нажатием, как у пользователя: клик ждёт, пока уйдёт заставка. Вкладка открылась, когда
        экран получил ответ API долгов и показал свой заголовок."""
        with self.page.expect_response(lambda response: "/api/debts" in response.url) as debts:
            self.page.get_by_role("button", name="Долги", exact=True).click()
        assert debts.value.ok, f"API долгов ответил {debts.value.status}"
        self.page.get_by_role("heading", name="Долги", level=1).wait_for()

    def start(self, name: str) -> Scenario:
        """Сценарий Mini App с двумя первыми шагами: открыть приложение и вкладка «Долги»."""
        return Scenario.mini_app(name, self.open_app, self.open_debts_tab)

    def seed(self) -> None:
        """Демо-данные scripts/seed_demo.py в базу теста: операции месяца и долги — сервисом долгов."""
        _ask(seed(self.db_url))

    def api(self, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
        """Запрос к API теста от имени пользователя Mini App: (код, тело JSON)."""
        request = urllib.request.Request(
            self.url.rstrip("/") + quote(path, safe="/?=&"), method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"X-Telegram-Init-Data": self.init_data, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def get(self, path: str):
        status, body = self.api("GET", path)
        assert status == 200, f"GET {path}: {status} {body}"
        return body

    def expect_status(self, status: int) -> None:
        """Тест ждёт ответ API с этим кодом: строка браузера о нём — не ошибка консоли."""
        self.expected_statuses.add(status)

    def on_console(self, message) -> None:
        if message.type != "error":
            return
        source = message.location.get("url", "")
        if "net::ERR_FAILED" in message.text and not source.startswith(self.url):
            return  # внешний запрос (шрифты) отменил сам тест — _route
        failed = HTTP_FAIL_LINE.match(message.text)
        if not (failed and int(failed.group(1)) in self.expected_statuses):
            self.errors.append(f"консоль: {message.text} ({source})")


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
    """Mini App в Edge на своей базе и своём сервере; после теста — ни одной ошибки страницы и консоли."""
    if not DIST_INDEX.is_file():
        pytest.skip("нет сборки Mini App mini_app/dist: cd mini_app, npm ci, npm run build")
    sync_api = pytest.importorskip("playwright.sync_api",
                                   reason="нет пакета playwright: pip install -r requirements-dev.txt")
    init_data = sign_init_data(user_id=DEMO_USER_ID)
    with backend() as (base, db_url), sync_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        try:
            context = browser.new_context(viewport=SCREEN, timezone_id=TIMEZONE, locale="ru-RU")
            context.add_init_script(telegram_stub(init_data))
            context.route("**/*", lambda route: _route(route, base))
            app = MiniApp(context.new_page(), f"{base}/", db_url=db_url, init_data=init_data)
            app.page.on("pageerror", lambda error: app.errors.append(str(error)))
            app.page.on("console", app.on_console)
            yield app
        finally:
            browser.close()
    if app.errors:
        pytest.fail(f"ошибки страницы: {app.errors}")
