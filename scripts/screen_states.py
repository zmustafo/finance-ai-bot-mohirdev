"""Стенд состояний вкладки «Долги» на подменённом API: собранный Mini App (mini_app/dist) раздаётся с 127.0.0.1
на свободном порту, Edge без окна открывает его с подставленным Telegram, все запросы /api/** отвечает файл
scripts/fixtures/screen_states.json. Сервер API, база и бот не нужны.

    python scripts/screen_states.py --state list --theme light --lang ru
    python scripts/screen_states.py --all      # все состояния файла в обеих темах на ru и uz

Файл ответов — в виде договора API (docs/api-debts.md): {status, body}, сроки — метками {{today±N}}, которые стенд
заменяет датой по местному календарю; "hold": true — ответ не отдаётся, на снимке запрос ещё идёт (состояние loading).
Вместо одного ответа можно дать список: ответы отдаются по очереди, последний повторяется (карточка до и после записи).
Служебные ключи состояния: "_base" — взять ответы другого состояния (с его "_base") и положить свои поверх; "_wait" — data-state экрана,
которого ждать (по умолчанию имя состояния); "_tab" — вкладка нижнего меню, которую открыть (TAB_IDS в App.tsx,
по умолчанию "debts"; на другой вкладке data-state не ждётся); "_steps" — шаги после загрузки по порядку: {"click": селектор}
(с "at": [x, y] — нажать в этой точке элемента, с "count": 2 — двойное нажатие),
{"fill": селектор, "text": текст}, {"press": клавиша} — действия пользователя, их число печатается; {"expect": выражение JS}
— ждать, пока станет истинным; {"wait": мс} — ждать заданное время; {"posts": N} — сколько запросов на запись (не GET, кроме /api/session/) ушло к этому шагу; {"body": {...}} —
поля тела последнего такого запроса; {"shot": имя} — промежуточный снимок. Тело каждого запроса на запись печатается.
Вопрос confirm() страницы стенд принимает (как нажатие «ОК») и печатает его текст.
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
TAB_IDS = ["dashboard", "debts", "transactions", "chat"]  # кнопки нижнего меню по порядку — TAB_IDS в mini_app/src/App.tsx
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


def with_base(data: dict, state: str) -> dict:
    """Ответы состояния поверх его "_base"; у базы может быть своя база (person → list)."""
    own = data[state]
    return {**(with_base(data, own["_base"]) if own.get("_base") else {}), **own}


def load_responses(path: Path, state: str, lang: str, today: date) -> dict:
    data = json.loads(fill_dates(path.read_text(encoding="utf-8"), today))
    states = [key for key in data if key not in ("_about", "app")]
    if state not in states:
        sys.exit(f"Нет состояния {state!r} в {path.name}: есть {', '.join(states)}")
    responses = {**data["app"], **with_base(data, state)}
    settings = "GET /api/users/settings"
    if settings in responses:  # App.tsx берёт язык из настроек пользователя
        entry = responses[settings]
        responses[settings] = {**entry, "body": {**entry["body"], "lang": lang}}
    return responses


def run_steps(page, steps: list[dict], writes: list[dict], out_dir: Path, stem: str, errors: list[str]) -> None:
    actions = 0
    for i, step in enumerate(steps, 1):
        if "click" in step:
            at = step.get("at")  # точка внутри элемента: фон листа в центре закрыт самим листом
            page.locator(step["click"]).first.click(position={"x": at[0], "y": at[1]} if at else None,
                                                    click_count=step.get("count", 1))
        elif "fill" in step:
            page.locator(step["fill"]).first.fill(step["text"])
        elif "press" in step:
            page.keyboard.press(step["press"])
        elif "wait" in step:
            page.wait_for_timeout(step["wait"])
            continue
        elif "expect" in step:
            page.wait_for_function(step["expect"], timeout=5_000)  # ошибка Playwright — шаг не выполнен
            continue
        elif "posts" in step:
            if len(writes) != step["posts"]:
                errors.append(f"шаг {i}: запросов на запись {len(writes)}, ждали {step['posts']}")
            continue
        elif "body" in step:
            last = writes[-1] if writes else {}
            wrong = {k: last.get(k) for k, v in step["body"].items() if last.get(k) != v}
            if wrong:
                errors.append(f"шаг {i}: в теле запроса {wrong}, ждали {step['body']}")
            continue
        elif "shot" in step:
            page.wait_for_timeout(300)
            shot = out_dir / f"{stem}-{step['shot']}.png"
            page.screenshot(path=shot)
            print("Снимок:", shot)
            continue
        else:
            sys.exit(f"Неизвестный шаг {step}")
        actions += 1
    print("Шагов пользователя:", actions)


def on_dialog(dialog) -> None:
    print("Вопрос:", dialog.message)
    dialog.accept()


def run(args: argparse.Namespace) -> int:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright  # зависимость только для разработки

    loaded = load_responses(args.fixtures, args.state, args.lang, date.today())
    meta = {key: loaded.pop(key) for key in [k for k in loaded if k.startswith("_")]}
    responses = loaded
    fail_codes_expected = any(entry["status"] >= 400 for value in responses.values()
                              for entry in (value if isinstance(value, list) else [value]))
    errors: list[str] = []
    writes: list[dict] = []  # тела запросов на запись по порядку, кроме сессии
    served: dict[str, int] = {}  # сколько раз отдан ответ-список

    def answer_api(route, request) -> None:
        key = f"{request.method} {unquote(urlsplit(request.url).path)}"
        if request.method != "GET" and not key.startswith("POST /api/session/"):  # сессию App.tsx шлёт сам
            body = request.post_data_json if request.post_data else None
            writes.append(body or {})
            print("Запрос:", key, json.dumps(body, ensure_ascii=False))
        if key not in responses:
            errors.append(f"нет ответа в файле: {request.method} {request.url}")
            route.fulfill(status=501, content_type="application/json", body='{"detail": "нет в файле ответов"}')
            return
        entry = responses[key]
        if isinstance(entry, list):  # по очереди, последний повторяется
            entry = entry[min(served.get(key, 0), len(entry) - 1)]
            served[key] = served.get(key, 0) + 1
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
    stem = f"debts-{args.state}-{args.theme}-{args.lang}"
    out = args.out / f"{stem}{'-bottom' if args.bottom else ''}.png"
    args.out.mkdir(parents=True, exist_ok=True)
    server = serve_dist()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    color_scheme=args.theme)  # экран — как в scripts/demo_app.py --shots
            page.on("pageerror", lambda error: errors.append(f"ошибка страницы: {error}"))
            page.on("console", on_console)
            page.on("dialog", on_dialog)
            page.add_init_script(stub)
            page.route("https://telegram.org/js/telegram-web-app.js",
                       lambda route: route.fulfill(content_type="text/javascript", body=""))
            page.route("**/api/**", answer_api)
            try:
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
                tab = meta.get("_tab", "debts")
                page.locator("nav button").nth(TAB_IDS.index(tab)).click()  # ждёт, пока уйдёт заставка
                if tab == "debts":
                    wait_state = meta.get("_wait", args.state)
                    page.locator(f'.debts-list[data-state="{wait_state}"]').wait_for(timeout=10_000)  # pages/debts/List.tsx
                persons = responses.get("GET /api/debts/persons", {})
                if tab == "debts" and persons.get("status") == 200 and not persons.get("hold"):
                    for name in [p["person_name"] for p in persons["body"]]:
                        page.get_by_text(name, exact=True).first.wait_for(timeout=10_000)
                page.wait_for_timeout(800)  # анимация смены вкладки framer-motion
                if meta.get("_steps"):
                    run_steps(page, meta["_steps"], writes, args.out, stem, errors)
                    page.wait_for_timeout(300)
                if args.bottom:  # конец списка: последняя строка должна быть над кнопкой и меню
                    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                    page.wait_for_timeout(300)
                page.screenshot(path=out)
            except PlaywrightError as error:
                errors.append(f"прогон {args.state} остановлен (загрузка или шаг): {str(error).splitlines()[0]}")
                page.screenshot(path=out)
            browser.close()
    finally:
        server.shutdown()
    print("Снимок:", out)
    for error in errors:
        print("ОШИБКА", error, file=sys.stderr)
    return 1 if errors else 0


def run_all(args: argparse.Namespace) -> int:
    """Все состояния файла × обе темы × ru и uz; код 0, только если ни один прогон не упал."""
    data = json.loads(args.fixtures.read_text(encoding="utf-8"))
    states = [key for key in data if key not in ("_about", "app")]
    failed = []
    for state in states:
        for theme in ("light", "dark"):
            for lang in ("ru", "uz"):
                print(f"== {state} {theme} {lang}", flush=True)
                if run(argparse.Namespace(**{**vars(args), "state": state, "theme": theme, "lang": lang})):
                    failed.append(f"{state} {theme} {lang}")
    runs = len(states) * 4
    print(f"Прогонов: {runs}, упало: {len(failed)}" + (f" — {'; '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/screen_states.py", description=__doc__.splitlines()[0])
    parser.add_argument("--state", default="list", help="состояние из файла ответов: list, empty, error, loading, person, partial_return и др.")
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--lang", choices=("ru", "uz"), default="ru")
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "screen_states",
                        help="папка для снимка (по умолчанию — временная папка системы)")
    parser.add_argument("--bottom", action="store_true", help="снять экран, прокрученный до конца")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES, help="файл ответов API")
    parser.add_argument("--all", action="store_true", help="все состояния файла в обеих темах на ru и uz; итог — число прогонов и упавших")
    args = parser.parse_args(argv)
    if not (DIST / "index.html").exists():
        sys.exit("Нет сборки Mini App: cd mini_app, npm ci, npm run build")
    return run_all(args) if args.all else run(args)


if __name__ == "__main__":
    sys.exit(main())
