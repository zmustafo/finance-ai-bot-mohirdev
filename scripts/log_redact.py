#!/usr/bin/env python3
"""Очистка журнала промптов (ai-log/raw/) от секретов и личных данных.

Вызывается из log_prompt.py. Шаблоны лежат отдельно от PATTERNS в
secrets_patterns.py нарочно: по PATTERNS security_check.py блокирует правки,
а телефоны, e-mail и пути в обычном коде блокировать нельзя.
Порядок правил в redact_log() важен: сначала целые блоки, URL и ключи,
потом мелкие шаблоны, чтобы они не резали крупные на части.
Длина имён в шаблонах ограничена: хук работает на каждом промпте, и регулярка
с квадратичным перебором повесила бы отправку.

Тесты: python3 -m unittest discover -s scripts
"""
import re

from secrets_patterns import redact as redact_known_tokens

CARD_LABEL = "[REDACTED card number]"

# Приватный ключ целиком, от BEGIN до END; нет END — до конца текста.
PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
    r".*?(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|\Z)",
    re.DOTALL,
)

# Слитный кусок текста без пробелов и кавычек: в нём ищем подписанный initData Telegram.
NON_SPACE_RUN = re.compile(r"[^\s\"'`<>]+")
# Подпись initData (64 hex) у слова hash: initData, раскодированный с пробелами, и initDataUnsafe в JSON.
INIT_DATA_HASH = re.compile(r"(?P<key>\bhash\b[\"']?[ \t]*[:=][ \t]*[\"']?)[0-9a-f]{64}\b", re.IGNORECASE)

# Логин и пароль в URL: postgresql+asyncpg://user:pass@host/db. Пароль может содержать @,
# поэтому берём всё до последнего @ перед / или пробелом.
# shortcut: пароль с «/» (в URL его положено писать как %2F) не ловим; встретится — правило и тест.
URL_CREDENTIALS = re.compile(r"(?P<scheme>\b[A-Za-z][A-Za-z0-9+.\-]{0,30}://)[^\s/@:]*:[^\s/]+@")

# Значение переменной, в имени которой PASSWORD, SECRET, TOKEN, KEY или SLUG; имя остаётся.
# ИМЯ_КАК_В_ENV — по условию годится любое вхождение слова (ADMIN_SLUG, MAX_TOKENS).
# В имени со строчными буквами слово должно заканчивать часть имени (api_key, apiKey, x-api-key):
# так max_tokens, keyboard и tokenizer секретами не считаются.
# Пробел после «=» — только перед кавычкой или если он есть и до «=»: в «заполни ADMIN_SLUG= в .env» значения нет.
SECRET_VAR = re.compile(
    r"\b(?P<name>[A-Z0-9_]{0,40}(?:PASSWORD|SECRET|TOKEN|KEY|SLUG)[A-Z0-9_]{0,40}"
    r"|[A-Za-z0-9_]{0,40}(?i:password|secret|token|key|slug)(?![a-z])[A-Za-z0-9_]{0,40})\b"
    r"(?P<sep>[\"']?(?:[ \t]*:[ \t]*|=(?:[ \t]*(?=[\"']))?|[ \t]+=[ \t]*))"
    r"(?P<value>\"(?!\[REDACTED)[^\"\n]+\"|'(?!\[REDACTED)[^'\n]+'|(?![<\[{(=])[^\s\"'`]+)"
)
# Явный код, а не секрет: bot_token: str, primary_key=True, key=lambda ..., token: string.
CODE_WORDS = {
    "true", "false", "none", "null", "str", "int", "float", "bool", "bytes", "dict", "list",
    "any", "secretstr", "lambda", "self", "string", "number", "boolean", "object", "undefined",
}

# Ключ Fernet: 32 байта в base64url — 43 знака и «=». Нужна хоть одна строчная буква,
# чтобы не принять за ключ имя переменной из 43 заглавных перед «=».
FERNET_KEY = re.compile(
    r"(?<![A-Za-z0-9_\-])(?=[A-Za-z0-9_\-]{0,42}[a-z])[A-Za-z0-9_\-]{43}=(?![A-Za-z0-9_\-=])"
)

# Ключ API Yandex Cloud. Формат — из документации Yandex Cloud «Поиск секретов Yandex Cloud
# в открытых источниках»: yandex.cloud/ru/docs/security/operations/search-secrets (сверено 17.12.2026).
YANDEX_API_KEY = re.compile(r"(?<![A-Za-z0-9_\-])AQVN[A-Za-z0-9_\-]{35,38}(?![A-Za-z0-9_\-])")

# E-mail, в том числе с кириллицей в имени или домене.
EMAIL = re.compile(r"(?<![\w.%+\-])[\w.%+\-]+@[\w\-]+(?:\.[\w\-]+)*\.[^\W\d_]{2,}\b")

# Telegram ID — только рядом со словами из списка (в том числе tg://user?id=...); слово остаётся.
TELEGRAM_ID = re.compile(
    r"(?P<key>\b(?:owner_telegram_id|telegram_id|chat_id|user_id|id)\b[\"']?[ \t:=#—–-]{0,4}?)"
    r"(?P<num>-?\d{5,})\b",
    re.IGNORECASE,
)

# Телефоны Узбекистана: +998 или 998 и ещё 9 цифр; между цифрами — пробелы (и неразрывные),
# дефисы, скобки.
PHONE = re.compile(r"(?<![\w+])\+?998(?:[ \u00a0()\-]{0,3}\d){9}(?!\d)")

# Uzcard и Humo по условию убираем всегда — с любыми пробелами, переносами строк и дефисами внутри.
UZ_CARD = re.compile(r"(?<![^\W_])(?<![+\-.,])(?:8600|9860)(?:[\s\-]{0,2}\d){12}(?![^\W_])(?![.,]\d)")
UZ_CARD_PREFIXES = ("8600", "9860")

# Прочие карты: 13–19 цифр подряд или группы цифр через один и тот же разделитель (пробел,
# неразрывный пробел или дефис, один-два знака); первая группа — 4–6 цифр. Что из групп — карта,
# решает _card(). Подчёркивание перед номером не мешает (card_4111...).
# shortcut: разделитель внутри номера один и тот же, чтобы даты «2026-12-17 2026-12-18» не склеились
# в 16 цифр; номер с разными разделителями ловим только у Uzcard и Humo.
CARD = re.compile(
    r"(?<![^\W_])(?<![+\-.,])"
    r"(?:\d{13,19}|\d{4,6}(?P<sep>[ \u00a0\-]{1,2})\d{1,13}(?:(?P=sep)\d{1,13})*)"
    r"(?![^\W_])(?![.,]\d)"
)
MAX_CARD_DIGITS = 19

_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
IPV4 = re.compile(rf"(?<![\w.]){_OCTET}(?:\.{_OCTET}){{3}}(?!\w)(?!\.\d)")
KEEP_IPS = {"127.0.0.1", "0.0.0.0"}

# Пути с именем пользователя: C:\Users\<имя>, C:/Users/<имя>, /c/Users/<имя>, /home/<имя>,
# /Users/<имя>, \\wsl$\...\home\<имя>. Имя меняем на <user>; имя из 2–3 слов через пробел берём
# целиком, если за ним идёт разделитель пути или кавычка. Заглушки вроде <имя> не трогаем.
# shortcut: имя с пробелом в конце текста без кавычек заменится только первым словом; встретится — правило и тест.
_NAME = r"[^\\/\s\"'`<>:|?*]+"
USER_PATH = re.compile(
    r"(?P<prefix>\b[A-Za-z]:(?:\\+|/)(?i:users)(?:\\+|/)"
    r"|(?<![\w.])/(?:mnt/)?[A-Za-z]/(?i:users)/"
    r"|\\+home\\+"
    r"|(?<![\w.:/])/(?:home|Users)/)"
    rf"(?P<name>{_NAME}(?: {_NAME}){{0,2}}(?=[\\/\"'`])|{_NAME})"
)


def luhn_ok(digits: str) -> bool:
    """Контрольная сумма Луна: у настоящих номеров карт она сходится, у ~90% случайных — нет."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def is_card(digits: str) -> bool:
    if not 13 <= len(digits) <= MAX_CARD_DIGITS:
        return False
    return (len(digits) == 16 and digits.startswith(UZ_CARD_PREFIXES)) or luhn_ok(digits)


def _card_end(groups: list, start: int) -> int:
    """Конец самого длинного куска groups[start:end], похожего на карту; 0 — такого нет."""
    if len(groups[start]) < 4 or 6 < len(groups[start]) < 13:  # карту пишут группами по 4–6 или слитно
        return 0
    for end in range(min(len(groups), start + MAX_CARD_DIGITS), start, -1):
        if is_card("".join(groups[start:end])):
            return end
    return 0


def _card(m: re.Match) -> str:
    sep = m.group("sep")
    if sep is None:
        return CARD_LABEL if is_card(m.group(0)) else m.group(0)
    # Группы могут быть длиннее карты (сумма или год рядом): ищем карту внутри.
    groups = m.group(0).split(sep)
    out, i = [], 0
    while i < len(groups):
        end = _card_end(groups, i)
        out.append(CARD_LABEL if end else groups[i])
        i = end or i + 1
    return sep.join(out)


def _init_data(m: re.Match) -> str:
    token = m.group(0).lower().replace("%3d", "=")
    if "auth_date=" in token and "hash=" in token:
        return "[REDACTED Telegram initData]"
    return m.group(0)


def _secret_var(m: re.Match) -> str:
    head, value = m.group("name") + m.group("sep"), m.group("value")
    if value[0] in "\"'":
        return f"{head}{value[0]}[REDACTED secret value]{value[0]}"
    core = value.rstrip(".,;:)")  # знак препинания после значения — не часть секрета
    # shortcut: значение со скобкой считаем кодом (Field(), Optional[str]), поэтому пароль со скобками
    # без кавычек останется; встретится — сузить правило и добавить тест.
    if not core or core.lower() in CODE_WORDS or "(" in core or "[" in core:
        return m.group(0)
    return f"{head}[REDACTED secret value]{value[len(core):]}"


def _ip(m: re.Match) -> str:
    return m.group(0) if m.group(0) in KEEP_IPS else "[REDACTED IP]"


def redact_log(text: str) -> str:
    """Вернуть текст без секретов и личных данных."""
    text = PRIVATE_KEY.sub("[REDACTED private key]", text)
    text = NON_SPACE_RUN.sub(_init_data, text)
    text = INIT_DATA_HASH.sub(r"\g<key>[REDACTED Telegram initData hash]", text)
    text = URL_CREDENTIALS.sub(r"\g<scheme>[REDACTED credentials]@", text)
    text = redact_known_tokens(text)  # форматы ключей API из PATTERNS
    text = SECRET_VAR.sub(_secret_var, text)
    text = FERNET_KEY.sub("[REDACTED Fernet key]", text)
    text = YANDEX_API_KEY.sub("[REDACTED Yandex Cloud API key]", text)
    text = EMAIL.sub("[REDACTED email]", text)
    text = TELEGRAM_ID.sub(r"\g<key>[REDACTED Telegram ID]", text)
    text = PHONE.sub("[REDACTED phone]", text)
    text = UZ_CARD.sub(CARD_LABEL, text)
    text = CARD.sub(_card, text)
    text = IPV4.sub(_ip, text)
    return USER_PATH.sub(r"\g<prefix><user>", text)
