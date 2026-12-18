"""Mini App на демо-данных на своём компьютере: API с собранным Mini App на 127.0.0.1, вымышленные настройки
и тестовый токен бота (как в tests/conftest.py), база finance_demo из scripts/seed_demo.py. Бот не запускается.

    python -m scripts.demo_app          сервер и адрес Mini App со входом демо-пользователя; Ctrl+C — остановить
    python -m scripts.demo_app --shots  три снимка экрана в docs/readme/ и остановить (нужны playwright и Edge)

До запуска: python -m scripts.seed_demo и сборка Mini App (cd mini_app, npm ci, npm run build). Адрес действует
сутки: initData в нём подписан тестовым токеном, а API принимает подпись не старше суток.
"""
import argparse
import hashlib
import hmac
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlencode

from scripts.seed_demo import DEMO_ENV, DEMO_USER_ID

ROOT = Path(__file__).resolve().parents[1]
PORT = 8000
BASE = f"http://127.0.0.1:{PORT}"
# (вкладка, файл, до какой строки прокрутить): на «Мониторинге» сверху — сегодняшние операции по долгам,
# под ними — «Кофе», первая обычная операция, и обычные доходы и расходы по категориям
SHOTS = (("Главная", "01-dashboard.png", None), ("Мониторинг", "02-transactions.png", "Кофе"),
         ("Долги", "03-debts.png", None))


def sign_init_data(user_id: int, first_name: str) -> str:
    """initData по алгоритму из документации Telegram, подписанный тестовым токеном, — как в tests/conftest.py."""
    fields = {"auth_date": str(int(time.time())), "query_id": "demo-query",
              "user": json.dumps({"id": user_id, "first_name": first_name})}
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", DEMO_ENV["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def start_server() -> subprocess.Popen:
    """uvicorn api.main:app на 127.0.0.1 с настройками DEMO_ENV поверх окружения; ждёт ответа /health."""
    with socket.socket() as sock:  # иначе /health ответил бы чужой сервер, и снимки были бы его
        if sock.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"Порт {PORT} занят: останови другой сервер и запусти снова")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1",
                               "--port", str(PORT)], cwd=ROOT, env={**os.environ, **DEMO_ENV})
    for _ in range(60):
        if server.poll() is not None:
            sys.exit("Сервер не запустился: ошибка выше")
        try:
            with urllib.request.urlopen(f"{BASE}/health", timeout=1):
                return server
        except OSError:
            time.sleep(0.5)
    server.terminate()
    sys.exit("Сервер не ответил на /health за 30 секунд")


def take_shots(url: str) -> None:
    """Edge без окна (временный профиль), экран 390×844, масштаб 2; вкладки — кликами, как у пользователя,
    «Мониторинг» — прокруткой до первой обычной операции."""
    from playwright.sync_api import sync_playwright  # зависимость только для разработки

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.on("pageerror", lambda error: print("Ошибка страницы:", error))
        page.goto(url)
        for tab, name, scroll_to in SHOTS:
            page.get_by_role("button", name=tab, exact=True).click()  # ждёт, пока уйдёт заставка
            page.wait_for_load_state("networkidle")
            page.evaluate("window.scrollTo(0, 0)")
            if scroll_to:  # строка операции — верхней в кадре
                page.get_by_text(scroll_to, exact=True).evaluate(
                    "el => el.closest('[style*=\"cursor: pointer\"]').scrollIntoView({block: 'start'})")
            # shortcut: пауза на анимации и данные, а не ожидание данных — локальному API хватает;
            # на снимке заглушки загрузки — ждать текст экрана
            page.wait_for_timeout(1500)
            page.screenshot(path=ROOT / "docs" / "readme" / name)
        browser.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m scripts.demo_app", description="Mini App на демо-данных.")
    parser.add_argument("--shots", action="store_true", help="снять три экрана в docs/readme/ и остановить сервер")
    args = parser.parse_args(argv)
    if not (ROOT / "mini_app" / "dist" / "index.html").exists():
        sys.exit("Нет сборки Mini App: cd mini_app, npm ci, npm run build")
    # telegram-web-app.js берёт initData из адреса страницы: параметр tgWebAppData после #
    url = f"{BASE}/#tgWebAppData={quote(sign_init_data(DEMO_USER_ID, 'Демо'), safe='')}"
    server = start_server()
    try:
        if args.shots:
            take_shots(url)
            print("Снимки:", ", ".join(f"docs/readme/{name}" for _, name, _ in SHOTS))
        else:
            print(f"Mini App на демо-данных — открой в браузере (адрес действует сутки):\n{url}\nCtrl+C — остановить")
            server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    main()
