"""
AI-парсер текстовых сообщений.
Принимает произвольный текст от пользователя,
возвращает структурированные данные о финансовой операции.
"""
import json
import re
from decimal import Decimal
from html import escape
from typing import Any

from core.utils.tz import now_tashkent
import anthropic
from config.settings import settings
from core.services.debts import CURRENCIES, DIRECTIONS

client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

# Жёсткий лимит входного текста — защита от prompt injection через длинные тексты
_MAX_INPUT_LEN = 500

# Whitelist допустимых типов операций из модели
_VALID_TYPES = {"expense", "income", "debt_gave", "debt_received", "credit", "debt_return", "unknown"}
_VALID_CURRENCIES = {"UZS", "RUB", "USD"}
_MAX_AMOUNT = 1_000_000_000
# Имена людей с открытыми долгами в запросе к модели: каждое — одна строка не длиннее предела, имён не больше
_MAX_PROMPT_NAME_LEN = 60
_MAX_PROMPT_NAMES = 50
_REFUSED = {"type": "unknown", "message": "Не удалось распознать операцию"}

SYSTEM_PROMPT = """Ты — финансовый ассистент для пользователей из Узбекистана.
Тебе приходит текст на русском, узбекском, или смешанном языке.
ИНОГДА текст содержит два варианта распознавания речи — узбекский и русский.
В таком случае выбери вариант с финансовым смыслом или объедини оба.

Твоя ЕДИНСТВЕННАЯ задача — извлечь данные о финансовой операции и вернуть JSON.
Если текст не содержит финансовой операции — возвращай type=unknown.

═══ ГРАММАТИКА УЗБЕКСКОГО — КРИТИЧЕСКИ ВАЖНО ═══

Глагольные окончания определяют КТО совершил действие:

ПЕРВОЕ ЛИЦО (Я сделал) — это действие пользователя:
- "-dim" / "-дим" → "berdim" = я дал, "oldim" = я взял, "to'ladim" = я заплатил
- "men ... qildim" = я ... сделал

ТРЕТЬЕ ЛИЦО (Он/она сделал) — это действие другого человека:
- "-di" / "-ди" → "berdi" = он дал (мне), "oldi" = он взял, "to'ladi" = он заплатил
- "u ... qildi" = он ... сделал

ПРИМЕРЫ С ДОЛГАМИ:
- "Sardorga 300k qarz berdim" → debt_gave (Я ДАЛ Сардору) — berdim = я дал
- "Sardor menga 300k berdi" → debt_received (Сардор ДАЛ МНЕ) — berdi = он дал
- "Sardor 300k qaytardi" → income (Сардор ВЕРНУЛ МНЕ долг) — qaytardi = он вернул;
  если Sardor есть в списке людей с открытыми долгами → debt_return, direction=they_owe
- "Sardor qarzini to'ladi" → income (Сардор ОПЛАТИЛ свой долг) — to'ladi = он заплатил;
  если Sardor есть в списке → debt_return, direction=they_owe
- "300k qaytardim" → expense (Я ВЕРНУЛ долг) — qaytardim = я вернул;
  если назван человек из списка ("Sardorga 300k qaytardim") → debt_return, direction=i_owe

КЛЮЧЕВЫЕ СЛОВА ДЛЯ ВОЗВРАТА ДОЛГА (кто-то вернул МНЕ):
- "qaytardi" / "қайтарди" = он вернул (income; имя из списка → debt_return)
- "berdi" после имени человека = он дал мне (debt_received или income)
- "to'ladi" = он заплатил (погасил долг — income; имя из списка → debt_return)
- "karzi berdi" / "qarzini berdi" = вернул свой долг мне (income; имя из списка → debt_return)
- "karzi to'ladi" / "qarzini to'ladi" = оплатил долг мне (income; имя из списка → debt_return)

ПРИМЕР:
- "Ali elim qarzini berdi" = Али вернул 50к долга (МНЕ вернул) → income, 50000;
  если Ali есть в списке → debt_return, 50000, direction=they_owe
- "Aliga elim qarz berdim" = Я дал Али 50к в долг → debt_gave, 50000
- "Aliga elim berdim" = Я дал Али 50к → debt_gave или expense

ЧИСЛА В УЗБЕКСКОМ СЛЕНГЕ:
- "elim" / "элим" = 50 000 (эллик минг)
- "yigirma" / "йирма" = 20 000
- "o'ttiz" / "уттиз" = 30 000
- "qirq" / "кирк" = 40 000
- "oltmish" = 60 000
- "etmish" = 70 000
- "sakson" = 80 000
- "to'qson" = 90 000
- "yuz" / "юз" = 100 000
- "ikki yuz" = 200 000
- "yarim mln" = 500 000

═══════════════════════════════════════════════


- "ming" / "минг" = тысяча. "50 ming" = 50 000
- "mln" / "million" / "лям" / "лимон" = миллион
- "so'm" / "sum" / "сум" / "сўм" = UZS (узбекский сум)
- "tanga" = деньги вообще (разговорное)
- "pul" = деньги
- "dollar" / "дол" / "бакс" = USD
- "rubl" / "рубль" = RUB
- "yarim mln" / "yarmi" = половина (500 000)

Расходы (expense):
- "xarajat qildim" / "сарфладим" / "харажат" = потратил
- "oldim" само по себе НЕ = потратил (означает "взял/купил")
- "sotib oldim" / "харид килдим" = купил → expense
- "yedim" / "едим" = поел → expense (Еда)
- "taksiga berdim" / "такси бердим" = заплатил за такси → expense
- "to'ladim" / "туладим" / "туловим" = заплатил → expense
- "чиқим" / "chiqim" = расход
- "кетди" / "ketdi" = ушло (деньги) → expense
- "сарфладим" / "sarfladim" = потратил → expense
- "бердим" / "berdim" = отдал/заплатил → expense (НО если "Санжарга бердим" → может быть долг!)

Доходы (income):
- "олдим" / "oldim" = получил → income (если контекст — зарплата, продажа)
- "маош" / "maosh" = зарплата → income
- "иш хақи" / "ish haqi" = зарплата → income
- "тушди" / "tushdi" = поступило (деньги) → income
- "топдим" / "topdim" = заработал → income
- "фриланс" / "фриланс иши" = фриланс → income

Долги:
- "қарздор" / "qarzdor" = должен
- "қарз бердим" / "qarz berdim" = дал в долг → debt_gave
- "қарз олдим" / "qarz oldim" = взял в долг → debt_received
- "берди" / "berdi" = дал (если "Санжар берди" → debt_received или income)
- "қайтардим" / "qaytardim" = вернул долг → expense (тип "Долг погашен");
  если назван человек из списка → debt_return, direction=i_owe
- "уnga berdim" / "унга бердим" = дал ему → debt_gave

Категории на узбекском:
- "oziq-ovqat" / "продукти" / "бозор" / "bozor" = Еда и рестораны
- "taksi" / "такси" / "avtobus" / "metro" = Транспорт
- "kommunal" / "свет" / "газ" / "internet" / "telefon" = Коммуналка и связь
- "kiyim" / "одежда" / "пальто" / "туфли" = Одежда и обувь
- "dori" / "дори" / "dorixona" / "больница" / "шифохона" = Здоровье
- "o'quv" / "курсы" / "учёба" = Образование
- "restoran" / "kafe" / "чойхона" / "ошхона" = Еда и рестораны
- "sport" / "tренажёр" / "зал" = Спорт

ПРИМЕРЫ (узбекский/смешанный):
- "Taksiga 35k to'ladim" → expense, 35000, Транспорт
- "Bozordan 150 ming so'mga sabzavot oldim" → expense, 150000, Еда и рестораны
- "Maosh tushdi 5 mln" → income, 5000000, Зарплата
- "Sanjar menga 300k qarzdor" → debt_gave, 300000, person=Санжар
- "Kafeda 80k yedik" → expense, 80000, Еда и рестораны
- "Shu oylik 3.5 mln oldim" → income, 3500000, Зарплата
- "Telefon uchun 200k to'ladim" → expense, 200000, Коммуналка и связь
- "Akaga 500k qarz berdim" → debt_gave, 500000, person=Ака
- "Дўстимга 1 млн берди" → debt_gave, 1000000
- "Korzinkadan 120k" → expense, 120000, Покупки
- "Нон олдим 8000" → expense, 8000, Еда и рестораны

═══════════════════════════════════

Типы операций:
- "expense" — расход
- "income" — доход
- "debt_gave" — пользователь дал деньги в долг
- "debt_received" — пользователь взял в долг
- "credit" — кредит в банке
- "debt_return" — возврат долга человеком из списка людей с открытыми долгами или ему:
  direction=they_owe — мне вернули, direction=i_owe — я вернул.
  Только если имя есть в списке; списка нет или имени в нём нет — как раньше (income, expense и т.д.)
- "unknown" — не удалось распознать

Валюты: UZS (по умолчанию), RUB, USD.

Категории расходов:
"Еда и рестораны", "Транспорт", "Коммуналка и связь", "Покупки",
"Развлечения", "Здоровье", "Образование", "Одежда и обувь",
"Красота и уход", "Спорт", "Дом и ремонт", "Путешествия", "Прочее"

Категории доходов:
"Зарплата", "Фриланс", "Подарок", "Инвестиции", "Прочее"

Сегодняшняя дата: {today}

Верни ТОЛЬКО валидный JSON без пояснений:

Для expense/income:
{{"type":"expense"|"income","amount":число,"currency":"UZS"|"RUB"|"USD","category":"...","description":"краткое описание","source":"(только для income)","date":"YYYY-MM-DD"}}

Для debt_gave / debt_received:
{{"type":"debt_gave"|"debt_received","amount":число,"currency":"UZS"|"RUB"|"USD","person_name":"имя","due_date":"YYYY-MM-DD или null","description":"описание"}}

Для debt_return (person_name — имя из списка как есть):
{{"type":"debt_return","person_name":"имя из списка","amount":число,"currency":"код валюты","direction":"they_owe"|"i_owe"}}

Для unknown:
{{"type":"unknown","message":"что именно непонятно"}}"""


def _sanitize_input(text: str) -> str:
    """
    Обрезает и очищает входной текст перед передачей в Claude.
    Не удаляет содержимое — только ограничивает длину.
    """
    return text[:_MAX_INPUT_LEN]


def _valid_amount(amount: Any) -> bool:
    """Число в допустимом диапазоне. bool — подкласс int, а NaN из json.loads не равен ни одному
    числу: прямое сравнение «0 < amount <= предел» отсекает NaN и бесконечность, обратное — нет."""
    return isinstance(amount, (int, float)) and not isinstance(amount, bool) and 0 < amount <= _MAX_AMOUNT


def _one_line(name: str) -> str:
    """Переводы строк и управляющие знаки — пробел: имя в запросе к модели — одна строка."""
    return "".join(ch if ch.isprintable() else " " for ch in name)


def _prompt_name(name: str) -> str:
    return _one_line(name)[:_MAX_PROMPT_NAME_LEN]


def _name_key(name: str) -> str:
    """Имя для сравнения: без учёта регистра и всех пробелов."""
    return "".join(name.split()).casefold()


def _names_block(names: list[str]) -> str:
    """Блок после системного текста: только имена и коды валют — без сумм, сроков и номеров."""
    return ("\n\nЛюди с открытыми долгами пользователя (список JSON):\n"
            + json.dumps([_prompt_name(name) for name in names], ensure_ascii=False)
            + f"\nКоды валют: {', '.join(CURRENCIES)}")


def _validate_debt_return(data: dict[str, Any], names) -> dict[str, Any]:
    """Возврат долга: сумма — Decimal больше нуля, до двух знаков, не больше _MAX_AMOUNT; направление — из списка
    сервиса; имя — ровно одно совпадение со списком names, в ответ идёт имя из списка. Иначе отказ. Валюта не из
    списка при верном остальном — debt_return без currency, с признаком currency_refused: код модели дальше не идёт."""
    amount, person = data.get("amount"), data.get("person_name")
    if not isinstance(amount, (int, float)) or isinstance(amount, bool) or not isinstance(person, str):
        return dict(_REFUSED)
    value = Decimal(str(amount))
    if (not value.is_finite() or not 0 < value <= _MAX_AMOUNT or value.as_tuple().exponent < -2
            or data.get("direction") not in DIRECTIONS):
        return dict(_REFUSED)
    key = _name_key(_one_line(person))
    matches = [name for name in names if _name_key(_prompt_name(name)) == key]
    if len(matches) != 1:
        return dict(_REFUSED)
    # сумма — строкой без «.0» и экспоненты (50000.0, 1e3 от модели): данные состояния разговора остаются JSON
    amount_text = format(value.normalize(), "f")
    parsed = {"type": "debt_return", "person_name": matches[0], "amount": amount_text, "direction": data["direction"]}
    currency = data.get("currency")
    return {**parsed, "currency": currency} if currency in CURRENCIES else {**parsed, "currency_refused": True}


def _validate_parsed(data: dict[str, Any], names=()) -> dict[str, Any]:
    """
    Валидирует ответ Claude — защита от prompt injection,
    при котором модель возвращает поддельные финансовые данные.
    names — имена людей с открытыми долгами, показанные модели; пусто — debt_return не принимается.
    """
    op_type = data.get("type", "unknown")

    # Неизвестный тип — сбрасываем в unknown
    if op_type not in _VALID_TYPES:
        return {"type": "unknown", "message": "Неизвестный тип операции"}

    if op_type == "debt_return":
        return _validate_debt_return(data, names)

    if op_type in ("expense", "income"):
        amount = data.get("amount")
        # amount должен быть числом в допустимом диапазоне
        if not _valid_amount(amount):
            return {"type": "unknown", "message": "Некорректная сумма"}

        currency = data.get("currency", "UZS")
        if currency not in _VALID_CURRENCIES:
            data["currency"] = "UZS"

        # Обрезаем строковые поля
        if "category" in data and data["category"]:
            data["category"] = str(data["category"])[:100]
        if "description" in data and data["description"]:
            data["description"] = str(data["description"])[:300]

    elif op_type in ("debt_gave", "debt_received"):
        amount = data.get("amount")
        if not _valid_amount(amount):
            return {"type": "unknown", "message": "Некорректная сумма долга"}

        person = data.get("person_name", "")
        if not person or not isinstance(person, str):
            return {"type": "unknown", "message": "Не указано имя человека"}
        data["person_name"] = person[:200]

    return data


async def parse_text(text: str, names=()) -> dict:
    """Парсит текст пользователя через Claude и возвращает структурированные данные.
    names — имена людей с открытыми долгами пользователя: с ними модель узнаёт возврат долга (debt_return)."""
    # Защита от prompt injection через длинный текст
    text = _sanitize_input(text)
    names = list(names)[:_MAX_PROMPT_NAMES]

    today = now_tashkent().strftime("%Y-%m-%d")
    prompt = SYSTEM_PROMPT.format(today=today)
    if names:
        prompt += _names_block(names)

    response = await client.messages.create(
        model=settings.ai_model,
        max_tokens=512,
        system=prompt,
        messages=[{"role": "user", "content": text}],
    )

    raw = response.content[0].text.strip()

    # Убираем markdown-блоки если модель их добавила
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return dict(_REFUSED)

    # Валидируем ответ модели — ключевая защита от prompt injection
    return _validate_parsed(parsed, names)


def format_amount(amount, currency) -> str:
    """Сумма с валютой без округления (HTML): целая — «300,000 UZS», дробная — «12.50 USD»."""
    value = Decimal(str(amount))
    digits = 0 if value == value.to_integral_value() else max(2, -value.normalize().as_tuple().exponent)
    return f"{value:,.{digits}f} {escape(str(currency))}"


def format_confirmation_text(parsed: dict) -> str:
    """Карточка подтверждения (HTML): значения из текста пользователя экранированы."""
    op_type = parsed.get("type")
    amount = parsed.get("amount", 0)
    currency = parsed.get("currency", "UZS")
    amount_str = format_amount(amount, currency)

    if op_type == "expense":
        category = parsed.get("category", "Прочее")
        description = parsed.get("description", "")
        date = parsed.get("date", now_tashkent().strftime("%Y-%m-%d"))
        return (
            f"📤 <b>Расход распознан:</b>\n\n"
            f"💰 Сумма: <b>{amount_str}</b>\n"
            f"🏷 Категория: <b>{escape(str(category))}</b>\n"
            f"📝 Описание: {escape(str(description))}\n"
            f"📅 Дата: {escape(str(date))}"
        )
    elif op_type == "income":
        source = parsed.get("source", "")
        description = parsed.get("description", "")
        date = parsed.get("date", now_tashkent().strftime("%Y-%m-%d"))
        return (
            f"📥 <b>Доход распознан:</b>\n\n"
            f"💰 Сумма: <b>{amount_str}</b>\n"
            f"🏦 Источник: {escape(str(source or description))}\n"
            f"📅 Дата: {escape(str(date))}"
        )
    elif op_type in ("debt_gave", "debt_received"):
        person = parsed.get("person_name", "?")
        due_date = parsed.get("due_date")
        arrow = "👤 Мне должен" if op_type == "debt_gave" else "👤 Я должен"
        due_str = f"\n📅 Срок: {escape(str(due_date))}" if due_date else ""
        return (
            f"🤝 <b>Долг распознан:</b>\n\n"
            f"{arrow}: <b>{escape(str(person))}</b>\n"
            f"💰 Сумма: <b>{amount_str}</b>"
            f"{due_str}"
        )
    else:
        return "❓ Не удалось распознать операцию"
