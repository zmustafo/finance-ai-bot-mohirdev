"""Mini App на демо-данных на своём компьютере: API с собранным Mini App на 127.0.0.1, вымышленные настройки
и тестовый токен бота (как в tests/conftest.py), база finance_demo из scripts/seed_demo.py. Бот не запускается.

    python -m scripts.demo_app          сервер и адрес Mini App со входом демо-пользователя; Ctrl+C — остановить
    python -m scripts.demo_app --shots  девять снимков экрана в docs/readme/ и остановить (нужны playwright и Edge)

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
SCREEN = {"width": 390, "height": 844}
# элементы с position: fixed (кнопка «＋», нижнее меню) поверх блока — как COVERED_BY в tests/e2e/test_home_layout.py
COVERED_BY = """el => {
    const r = el.getBoundingClientRect();
    return [...document.querySelectorAll('body *')]
        .filter(n => getComputedStyle(n).position === 'fixed' && n.getClientRects().length)
        .filter(n => { const f = n.getBoundingClientRect();
                       return f.left < r.right && f.right > r.left && f.top < r.bottom && f.bottom > r.top; })
        .map(n => n.tagName.toLowerCase());
}"""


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


def shoot(page, name: str, anchor) -> None:
    """Снимок, когда на экране данные, а не заглушка загрузки (anchor — их текст или строка), и anchor не двигается:
    проверка устойчивости Playwright — рамка элемента одна два кадра подряд, — а не пауза на анимацию."""
    anchor.wait_for()
    anchor.scroll_into_view_if_needed()  # ждёт устойчивости; anchor уже в кадре — не прокручивает
    page.screenshot(path=ROOT / "docs" / "readme" / name, animations="disabled")
    print("Снимок:", f"docs/readme/{name}")


def uzbek_settings(route) -> None:
    """Язык экран берёт из настроек пользователя в базе, у «Демо» — ru: для снимка на узбекском подменяем ответ."""
    response = route.fetch()
    route.fulfill(response=response, json={**response.json(), "lang": "uz"})


def open_app(browser, url: str, theme: str, lang: str):
    """Mini App в новом временном профиле: тема — в localStorage до загрузки страницы, язык — ответом настроек."""
    # графики Recharts при reduced motion рисуются сразу целиком: иначе кольцо «Топ расходов» снималось посреди анимации
    context = browser.new_context(viewport=SCREEN, device_scale_factor=2, reduced_motion="reduce")
    context.add_init_script(f"localStorage.setItem('theme', '{theme}')")
    if lang == "uz":
        context.route("**/api/users/settings", uzbek_settings)
    page = context.new_page()
    page.on("pageerror", lambda error: print("Ошибка страницы:", error))
    page.goto(url)
    return page


def shoot_dashboard(page) -> None:
    """09 и 01 — главная: верх с балансом месяца и конец страницы, где карточку «Долги» не закрывают ни кнопка «＋»,
    ни нижнее меню."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError  # зависимость только для разработки

    page.get_by_role("button", name="Главная", exact=True).click()  # ждёт, пока уйдёт заставка
    debts_block = page.locator('[data-debts="i_owe"]')
    debts_block.wait_for()
    # верх главной — пара «было / стало» к docs/readme/before/01-dashboard.png: баланс, доходы и расходы месяца
    shoot(page, "09-dashboard-top.png", page.get_by_text("Баланс месяца", exact=True))
    # прогноз приходит отдельным запросом, а 1-го и 2-го числа месяца главная его не рисует (Dashboard.tsx):
    # конец страницы считаем, когда карточки встали
    try:
        page.get_by_text("Прогноз на месяц", exact=True).wait_for(timeout=5000)
    except PlaywrightTimeoutError:
        print("Прогноза на главной нет: на снимке 01 его карточки не будет")
    # вкладка въезжает снизу на 12 px за 0,25 с (motion, App.tsx): прокрутка посреди въезда сдвинула бы кадр,
    # а scroll_into_view_if_needed ждёт, пока элемент перестанет двигаться
    debts_block.scroll_into_view_if_needed()
    # кадр — конец страницы: под последней карточкой, «Долги», отступ, и она выше кнопки «＋» (0.14.0); выше по
    # странице кнопка ложится на угол «Я должен»
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    covered = page.get_by_role("region", name="Долги").evaluate(COVERED_BY)
    if covered:
        sys.exit(f"Карточку «Долги» на главной закрывает {', '.join(covered)} — снимок 01 не снят")
    shoot(page, "01-dashboard.png", debts_block)


def shoot_monitoring(page) -> None:
    """02 — «Мониторинг»: сверху сегодняшние операции по долгам, «Кофе» — первая обычная, её строка — верхней."""
    page.get_by_role("button", name="Мониторинг", exact=True).click()
    coffee = page.get_by_text("Кофе", exact=True)
    coffee.wait_for()
    coffee.scroll_into_view_if_needed()  # конец въезда вкладки, как у снимка 01
    coffee.evaluate("el => el.closest('[style*=\"cursor: pointer\"]').scrollIntoView({block: 'start'})")
    shoot(page, "02-transactions.png", coffee)


def shoot_debts(page, browser, url: str) -> None:
    """03–06 — «Долги» на той же странице: список, лист «Новый долг», карточка Тимура, лист «Частично»; 07 и 08 —
    список в светлой теме и на узбекском, каждый в своём профиле браузера, который закрывается после снимка."""
    from playwright.sync_api import expect  # зависимость только для разработки

    page.get_by_role("button", name="Долги", exact=True).click()
    page.evaluate("window.scrollTo(0, 0)")
    shoot(page, "03-debts.png", page.locator('.debts-list[data-state="list"] .row').first)
    page.locator(".debts-list .bar button").click()  # «Новый долг»
    shoot(page, "04-debts-new.png", page.locator("#sheet-title"))
    page.keyboard.press("Escape")
    page.locator('.row.they:has-text("Тимур") .row-main').click()
    shoot(page, "05-debts-person.png", page.locator('.debts-person[data-state="ready"] .bal').first)
    page.locator('.debts-person .bal[data-dir="they_owe"][data-cur="UZS"] .btn-2').click()  # «Частично»
    page.locator('.sheet .chip[data-pct="50"]').click()
    expect(page.locator("#f-pamount")).not_to_have_value("")
    shoot(page, "06-debts-partial.png", page.locator("#sheet-title"))
    for theme, lang, tab, name in (("light", "ru", "Долги", "07-debts-light.png"),
                                   ("dark", "uz", "Qarzlar", "08-debts-uz.png")):
        other = open_app(browser, url, theme, lang)
        other.get_by_role("button", name=tab, exact=True).click()  # узбекская подпись — когда пришли настройки
        shoot(other, name, other.locator('.debts-list[data-state="list"] .row').first)
        other.context.close()


def take_shots(url: str) -> None:
    """Edge без окна, экран 390×844, масштаб 2; вкладки и кнопки — кликами, как у пользователя. Тёмная тема и
    русский, как у прежних снимков; список «Долгов» — ещё в светлой теме и на узбекском; верх главной (09) — пара
    к снимку «до» в docs/readme/before/. Профиль браузера закрывается, когда его снимки сняты."""
    from playwright.sync_api import sync_playwright  # зависимость только для разработки

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        page = open_app(browser, url, "dark", "ru")
        shoot_dashboard(page)
        shoot_monitoring(page)
        shoot_debts(page, browser, url)
        page.context.close()
        browser.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m scripts.demo_app", description="Mini App на демо-данных.")
    parser.add_argument("--shots", action="store_true", help="снять девять экранов в docs/readme/ и остановить сервер")
    args = parser.parse_args(argv)
    if not (ROOT / "mini_app" / "dist" / "index.html").exists():
        sys.exit("Нет сборки Mini App: cd mini_app, npm ci, npm run build")
    # telegram-web-app.js берёт initData из адреса страницы: параметр tgWebAppData после #
    url = f"{BASE}/#tgWebAppData={quote(sign_init_data(DEMO_USER_ID, 'Демо'), safe='')}"
    server = start_server()
    try:
        if args.shots:
            take_shots(url)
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
