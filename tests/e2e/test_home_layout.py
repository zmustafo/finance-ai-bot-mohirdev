"""Главная Mini App на экране 390 px (этап 4, замечания к снимку docs/readme/01-dashboard.png выпуска 0.13.0):
легенда «Топ расходов» не уходит за край, последний блок при прокрутке до конца не под кнопкой «＋», заголовки
идут по уровням; при «уменьшить движение» лента модулей сама не едет, а волна карточки баланса стоит; в теме
«Авто» при светлой теме Telegram значки неактивных вкладок не белые. Данные — демо-засев scripts/seed_demo.py;
анимации выключены (prefers-reduced-motion) — блоки стоят на своих местах. Снимок — до проверок (E2E_SHOTS_DIR
или папка теста)."""
import pytest

from e2e.conftest import shot

expect = pytest.importorskip("playwright.sync_api", reason="нет пакета playwright").expect

# строки легенды: процент целиком в карточке и на экране, подпись — с многоточием и левее процента
LEGEND = """() => {
    const title = [...document.querySelectorAll('p')].find(p => p.textContent === 'Топ расходов');
    const card = title.parentElement.getBoundingClientRect();
    return [...title.parentElement.querySelectorAll('p')].filter(p => /^\\d+%$/.test(p.textContent)).map(p => {
        const pct = p.getBoundingClientRect(), label = p.previousElementSibling;
        return {pct: p.textContent, inside: pct.left >= card.left && pct.right <= Math.min(card.right, innerWidth),
                ellipsis: getComputedStyle(label).textOverflow === 'ellipsis',
                before: label.getBoundingClientRect().right <= pct.left};
    });
}"""
# элементы с position: fixed (кнопка «＋», нижнее меню), которые закрывают блок
COVERED_BY = """el => {
    const r = el.getBoundingClientRect();
    return [...document.querySelectorAll('body *')]
        .filter(n => getComputedStyle(n).position === 'fixed' && n.getClientRects().length)
        .filter(n => { const f = n.getBoundingClientRect();
                       return f.left < r.right && f.right > r.left && f.top < r.bottom && f.bottom > r.top; })
        .map(n => n.tagName.toLowerCase());
}"""


def _home(mini_app):
    """Главная на демо-данных без анимаций: заставка ушла, блок «Долги» показал итог."""
    mini_app.seed()
    mini_app.page.emulate_media(reduced_motion="reduce")
    mini_app.open_app()
    # заставка 2,3 с лежит поверх уже загруженной главной; клик по вкладке ждёт, пока она уйдёт, как open_debts_tab
    mini_app.page.get_by_role("button", name="Главная", exact=True).click()
    expect(mini_app.page.get_by_role("region", name="Долги")).to_contain_text("+1 700 000 UZS")
    return mini_app.page


def test_expense_legend_percent_fits_screen(mini_app, tmp_path):
    """Легенда «Топ расходов» на 390 px: подпись категории сжимается с многоточием, процент виден целиком."""
    page = _home(mini_app)
    page.get_by_text("Топ расходов", exact=True).scroll_into_view_if_needed()
    shot(page, tmp_path, "home-legend", full_page=False)

    rows = page.evaluate(LEGEND)
    assert rows and all(row["inside"] and row["ellipsis"] and row["before"] for row in rows), rows


def test_last_block_above_add_button_at_page_end(mini_app, tmp_path):
    """Главная прокручена до конца: последний блок («Долги» на демо-данных) не закрыт ни кнопкой «＋», ни меню."""
    page = _home(mini_app)
    block = page.get_by_role("region", name="Долги")
    assert block.evaluate("el => !el.nextElementSibling"), "после блока «Долги» есть ещё блок: проверять последний"
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    shot(page, tmp_path, "home-end", full_page=False)

    assert block.evaluate(COVERED_BY) == []


def test_home_headings_go_by_level(mini_app):
    """Заголовки главной по порядку уровней: один h1 «Главная», дальше без пропуска уровня (блок «Долги» — h2)."""
    page = _home(mini_app)
    levels = page.evaluate("() => [...document.querySelectorAll('h1, h2, h3, h4, h5, h6')].map(h => +h.tagName[1])")

    assert levels[:1] == [1] and levels.count(1) == 1, levels
    assert all(b - a <= 1 for a, b in zip(levels, levels[1:])), levels
    expect(page.get_by_role("heading", level=1)).to_have_text("Главная")


def test_modules_strip_does_not_move_with_reduced_motion(mini_app):
    """Система просит уменьшить движение (prefers-reduced-motion: reduce): лента модулей главной сама не едет —
    за полторы секунды её положение то же; листать её рукой есть куда."""
    page = _home(mini_app)
    strip = page.locator("[data-modules]")
    before, room = strip.evaluate("el => [el.scrollLeft, el.scrollWidth - el.clientWidth]")
    page.wait_for_timeout(1500)

    assert room > 0, "ленту некуда листать: проверка ничего бы не показала"
    assert strip.evaluate("el => el.scrollLeft") == before


@pytest.mark.parametrize("mini_app", [{"lang": "ru", "theme": "light"}], indirect=True)
def test_inactive_tab_icons_not_white_in_auto_light_theme(mini_app):
    """Тема «Авто» (её кладёт заглушка Telegram в e2e/conftest.py) и светлая тема Telegram: значки неактивных вкладок
    нижнего меню не белые — белые на светлом меню не видны. App.tsx сравнивал с 'light' саму настройку «auto»."""
    page = _home(mini_app)
    colors = page.locator("nav svg *").evaluate_all(
        "els => els.flatMap(el => [el.getAttribute('fill'), el.getAttribute('stroke')]).filter(c => c && c !== 'none')")

    assert colors and not [c for c in colors if c.replace(" ", "").startswith("rgba(255,255,255")], colors


def _wave_frames(page) -> int:
    """Разных кадров волны внизу карточки баланса из четырёх через 0,5 с."""
    wave = page.locator("[data-wave]")
    frames = []
    for _ in range(4):
        frames.append(wave.screenshot(animations="disabled"))
        page.wait_for_timeout(500)
    return len(set(frames))


def test_balance_wave_stands_still_with_reduced_motion(mini_app):
    """Система просит уменьшить движение: волна внизу карточки баланса стоит — четыре кадра через 0,5 с одинаковы.
    Волна — SVG-анимация <animate> (период 3 с): её не останавливают ни CSS, ни animations="disabled" у снимка
    Playwright. Кадров четыре, а не два: два кадра движущейся волны совпадают, если легли симметрично её середине."""
    page = _home(mini_app)

    distinct = _wave_frames(page)

    assert distinct == 1, f"разных кадров: {distinct} из 4"


def test_balance_wave_follows_reduced_motion_change(mini_app):
    """«Уменьшить движение» сняли, затем включили при открытой главной: волна сразу едет, затем сразу стоит — без
    перезагрузки и без другой перерисовки главной (замечание независимой проверки выпуска 0.15.0)."""
    page = _home(mini_app)

    page.emulate_media(reduced_motion="no-preference")
    page.wait_for_timeout(300)
    moving = _wave_frames(page)
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_timeout(300)
    still = _wave_frames(page)

    assert moving > 1, "настройку сняли — волна стоит"
    assert still == 1, f"настройку включили — волна едет: разных кадров {still} из 4"
