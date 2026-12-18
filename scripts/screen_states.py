"""Стенд состояний вкладки «Долги» на подменённом API: собранный Mini App (mini_app/dist) раздаётся с 127.0.0.1
на свободном порту, Edge без окна открывает его с подставленным Telegram, все запросы /api/** отвечает файл
scripts/fixtures/screen_states.json. Сервер API, база и бот не нужны.

    python scripts/screen_states.py --state list --theme light --lang ru

Ошибка прогона (код 1): запрос /api, которого нет в файле ответов, ошибка страницы или ошибка в консоли, вкладка
не дошла до своего состояния. До запуска: cd mini_app, npm ci, npm run build; нужны playwright и Edge.
"""
import argparse
import functools
import json
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "mini_app" / "dist"
FIXTURES = ROOT / "scripts" / "fixtures" / "screen_states.json"
DEMO_USER = {"id": 700000100, "first_name": "Демо"}  # вымышленный, как DEMO_USER_ID в scripts/seed_demo.py
DEBTS_TAB = 1  # вторая кнопка нижнего меню — TAB_IDS в mini_app/src/App.tsx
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


def load_responses(path: Path, state: str, lang: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if state not in data["states"]:
        sys.exit(f"Нет состояния {state!r} в {path.name}: есть {', '.join(data['states'])}")
    responses = {**data["common"], **data["states"][state]}
    settings = "GET /api/users/settings"
    if settings in responses:  # App.tsx берёт язык из настроек пользователя
        responses[settings] = {**responses[settings], "lang": lang}
    return responses


def run(args: argparse.Namespace) -> int:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright  # зависимость только для разработки

    responses = load_responses(args.fixtures, args.state, args.lang)
    errors: list[str] = []

    def answer_api(route, request) -> None:
        key = f"{request.method} {urlsplit(request.url).path}"
        if key not in responses:
            errors.append(f"нет ответа в файле: {request.method} {request.url}")
            route.fulfill(status=501, content_type="application/json", body='{"detail": "нет в файле ответов"}')
            return
        route.fulfill(content_type="application/json", body=json.dumps(responses[key], ensure_ascii=False))

    stub = TELEGRAM_STUB % json.dumps({"theme": args.theme, "lang": args.lang, "user": DEMO_USER,
                                       "initData": "query_id=screen-states&user=" + quote(json.dumps(DEMO_USER))})
    out = args.out / f"debts-{args.state}-{args.theme}-{args.lang}.png"
    args.out.mkdir(parents=True, exist_ok=True)
    server = serve_dist()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    color_scheme=args.theme)  # экран — как в scripts/demo_app.py --shots
            page.on("pageerror", lambda error: errors.append(f"ошибка страницы: {error}"))
            page.on("console", lambda msg: msg.type == "error" and errors.append(f"ошибка в консоли: {msg.text}"))
            page.add_init_script(stub)
            page.route("https://telegram.org/js/telegram-web-app.js",
                       lambda route: route.fulfill(content_type="text/javascript", body=""))
            page.route("**/api/**", answer_api)
            try:
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
                page.locator("nav button").nth(DEBTS_TAB).click()  # ждёт, пока уйдёт заставка
                names = [p["person_name"] for p in responses.get("GET /api/debts/persons", [])]
                for name in names or ["🤝"]:  # 🤝 — значок пустого списка в Debts.tsx
                    page.get_by_text(name, exact=True).first.wait_for(timeout=10_000)
                page.wait_for_timeout(800)  # анимация появления строк framer-motion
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
    parser.add_argument("--state", default="list", help="состояние из файла ответов: list, empty")
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--lang", choices=("ru", "uz"), default="ru")
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "screen_states",
                        help="папка для снимка (по умолчанию — временная папка системы)")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES, help="файл ответов API")
    args = parser.parse_args(argv)
    if not (DIST / "index.html").exists():
        sys.exit("Нет сборки Mini App: cd mini_app, npm ci, npm run build")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
