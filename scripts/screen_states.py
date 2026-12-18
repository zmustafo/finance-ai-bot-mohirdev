"""Стенд состояний вкладки «Долги» на подменённом API: собранный Mini App (mini_app/dist) раздаётся с 127.0.0.1
на свободном порту, Edge без окна открывает его с подставленным Telegram, все запросы /api/** отвечает файл
scripts/fixtures/screen_states.json. Сервер API, база и бот не нужны.

    python scripts/screen_states.py --state list --theme light --lang ru

Файл ответов — в виде договора API (docs/api-debts.md): {status, body}, сроки — метками {{today±N}}, которые стенд
заменяет датой по местному календарю; "hold": true — ответ не отдаётся, на снимке запрос ещё идёт (состояние loading).
Ошибка прогона (код 1): запрос /api, которого нет в файле ответов, ошибка страницы или ошибка в консоли (кроме строки
браузера о коде ≥ 400, если этот код задан в файле), вкладка не дошла до своего состояния (data-state экрана). До запуска: cd mini_app, npm ci, npm run build; нужны playwright и Edge.
"""
import argparse
import functools
import json
import re
import sys
import tempfile
import threading
from datetime import date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "mini_app" / "dist"
FIXTURES = ROOT / "scripts" / "fixtures" / "screen_states.json"
DEMO_USER = {"id": 700000100, "first_name": "Демо"}  # вымышленный, как DEMO_USER_ID в scripts/seed_demo.py
DEBTS_TAB = 1  # вторая кнопка нижнего меню — TAB_IDS в mini_app/src/App.tsx
TODAY_MARK = re.compile(r"\{\{today([+-]\d+)?\}\}")
# строка браузера на ответ с кодом ≥ 400; разрешена, только если такой код задан в файле ответов
HTTP_FAIL_LINE = "Failed to load resource: the server responded with a status of"
# window.Telegram.WebApp до скриптов страницы: SDK с telegram.org не грузится (ответ — пустой скрипт), поэтому
# заглушка «Dev mock» из index.html видит initData и ничего не меняет. Язык и тема — как их хранит App.tsx.
TELEGRAM_STUB = """(() => {
  const p = %s, noop = () => {}, inset = {top: 0, bottom: 0, left: 0, right: 0};
  localStorage.setItem('theme', p.theme);
  localStorage.setItem('lang', p.lang);
  window.Telegram = {WebApp: {
    initData: p.initData, initDataUnsafe: {user: p.user}, colorScheme: p.theme, themeParams: {},
    platform: 'ios', version: '8.0', safeAreaInset: inset, contentSafeAreaInset: inset,
    ready: noop, expand: noop, close: noop, onEvent: noop, offEvent: noop,
    HapticFeedback: {impactOccurred: noop, notificationOccurred: noop, selectionChanged: noop},
  }};
})();"""


class DistHandler(SimpleHTTPRequestHandler):
    # типы явно: на Windows реестр может отдать .js как text/plain, и модуль страницы не загрузится
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".css": "text/css",
                      ".html": "text/html", ".svg": "image/svg+xml", ".json": "application/json"}

    def log_message(self, *args) -> None:
        pass


def serve_dist() -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(DistHandler, directory=str(DIST)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def fill_dates(text: str, today: date) -> str:
    return TODAY_MARK.sub(lambda m: (today + timedelta(days=int(m.group(1) or 0))).isoformat(), text)


def load_responses(path: Path, state: str, lang: str, today: date) -> dict:
    data = json.loads(fill_dates(path.read_text(encoding="utf-8"), today))
    states = [key for key in data if key not in ("_about", "app")]
    if state not in states:
        sys.exit(f"Нет состояния {state!r} в {path.name}: есть {', '.join(states)}")
    responses = {**data["app"], **data[state]}
    settings = "GET /api/users/settings"
    if settings in responses:  # App.tsx берёт язык из настроек пользователя
        entry = responses[settings]
        responses[settings] = {**entry, "body": {**entry["body"], "lang": lang}}
    return responses


def run(args: argparse.Namespace) -> int:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright  # зависимость только для разработки

    responses = load_responses(args.fixtures, args.state, args.lang, date.today())
    fail_codes_expected = any(entry["status"] >= 400 for entry in responses.values())
    errors: list[str] = []

    def answer_api(route, request) -> None:
        key = f"{request.method} {unquote(urlsplit(request.url).path)}"
        if key not in responses:
            errors.append(f"нет ответа в файле: {request.method} {request.url}")
            route.fulfill(status=501, content_type="application/json", body='{"detail": "нет в файле ответов"}')
            return
        entry = responses[key]
        if entry.get("hold"):
            return  # ответ задержан: запрос висит до конца прогона
        route.fulfill(status=entry["status"], content_type="application/json",
                      body=json.dumps(entry["body"], ensure_ascii=False))

    def on_console(msg) -> None:
        if msg.type != "error" or (fail_codes_expected and msg.text.startswith(HTTP_FAIL_LINE)):
            return
        errors.append(f"ошибка в консоли: {msg.text}")

    stub = TELEGRAM_STUB % json.dumps({"theme": args.theme, "lang": args.lang, "user": DEMO_USER,
                                       "initData": "query_id=screen-states&user=" + quote(json.dumps(DEMO_USER))})
    out = args.out / f"debts-{args.state}-{args.theme}-{args.lang}{'-bottom' if args.bottom else ''}.png"
    args.out.mkdir(parents=True, exist_ok=True)
    server = serve_dist()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    color_scheme=args.theme)  # экран — как в scripts/demo_app.py --shots
            page.on("pageerror", lambda error: errors.append(f"ошибка страницы: {error}"))
            page.on("console", on_console)
            page.add_init_script(stub)
            page.route("https://telegram.org/js/telegram-web-app.js",
                       lambda route: route.fulfill(content_type="text/javascript", body=""))
            page.route("**/api/**", answer_api)
            try:
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
                page.locator("nav button").nth(DEBTS_TAB).click()  # ждёт, пока уйдёт заставка
                page.locator(f'.debts-list[data-state="{args.state}"]').wait_for(timeout=10_000)  # pages/debts/List.tsx
                persons = responses.get("GET /api/debts/persons", {})
                if persons.get("status") == 200 and not persons.get("hold"):
                    for name in [p["person_name"] for p in persons["body"]]:
                        page.get_by_text(name, exact=True).first.wait_for(timeout=10_000)
                page.wait_for_timeout(800)  # анимация смены вкладки framer-motion
                if args.bottom:  # конец списка: последняя строка должна быть над кнопкой и меню
                    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                    page.wait_for_timeout(300)
                page.screenshot(path=out)
            except PlaywrightError as error:
                errors.append(f"вкладка не дошла до состояния {args.state}: {str(error).splitlines()[0]}")
                page.screenshot(path=out)
            browser.close()
    finally:
        server.shutdown()
    print("Снимок:", out)
    for error in errors:
        print("ОШИБКА", error, file=sys.stderr)
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/screen_states.py", description=__doc__.splitlines()[0])
    parser.add_argument("--state", default="list", help="состояние из файла ответов: list, empty, error, loading")
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--lang", choices=("ru", "uz"), default="ru")
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "screen_states",
                        help="папка для снимка (по умолчанию — временная папка системы)")
    parser.add_argument("--bottom", action="store_true", help="снять экран, прокрученный до конца")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES, help="файл ответов API")
    args = parser.parse_args(argv)
    if not (DIST / "index.html").exists():
        sys.exit("Нет сборки Mini App: cd mini_app, npm ci, npm run build")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
