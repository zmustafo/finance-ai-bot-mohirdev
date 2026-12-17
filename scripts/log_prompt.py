#!/usr/bin/env python3
"""Сохраняет каждый промпт к ИИ в ai-log/raw/ГГГГ-ММ-ДД.md.

Хук «промпт отправлен»: Claude Code (UserPromptSubmit), Codex (UserPromptSubmit)
и Gemini CLI (BeforeAgent). Все три присылают на stdin JSON с полем "prompt".
Перед записью log_redact.redact_log() заменяет секреты и личные данные (ключи,
номера карт, телефоны, e-mail, пути с именем пользователя...) на [REDACTED ...],
чтобы они не попали в git. Если очистка упала, вместо промпта в журнал идёт
строка [prompt not saved: redaction error]. Промпт хук не блокирует: что бы
ни случилось, печатает "{}" и выходит с кодом 0.

Отчёт субагента и уведомление о фоновой задаче — не промпты, хотя Claude Code
присылает их в том же поле, одни или склеенными с промптом. Для claude-code хук
узнаёт их по точному формату и вырезает (drop_service_blocks): на месте блока
в журнале остаётся строка [service block not saved: N lines], а если, кроме
блоков, ничего не было, запись не создаётся. Блок внутри закрытого блока кода
(ограда ``` или ~~~, как в Markdown) — пример разработчика, его хук не трогает. Если вне блоков осталась
строка, похожая на часть блока (is_trace), вместо промпта идёт строка
[prompt not saved: unrecognized service block]: лучше заглушка, чем отчёт
в публичном репо. Codex и Gemini CLI служебных блоков не присылают: их промпт
пишется как есть.

Вручную (запись уйдёт во временную папку, а не в ai-log/raw/ репо):
  echo '{"prompt":"hello"}' | CLAUDE_PROJECT_DIR="$(mktemp -d)" python3 scripts/log_prompt.py claude-code
"""
import datetime
import json
import os
import re
import sys
from typing import Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REDACTION_ERROR = "[prompt not saved: redaction error]"
UNRECOGNIZED_BLOCK = "[prompt not saved: unrecognized service block]"
CUT_BLOCK = "[service block not saved: {} lines]"
REPORT_OPENING, REPORT_CLOSING = "<agent-message from=", "</agent-message>"
REPORT_MARKER = "[Subagent hand-back]"
REPORT_INDENT = "  "  # харнесс сдвигает каждую строку отчёта и заметки над строкой-пометкой
NOTIFICATION_OPENING, NOTIFICATION_CLOSING = "<task-notification>", "</task-notification>"
TASK_ID = "<task-id>"
FIELD_END = re.compile(r"</[\w-]+>$")  # строка поля уведомления кончается его закрывающим тегом
# След блока, не узнанного по точному формату: строка начинается с одного из TRACE_STARTS
# или с тега из пары TRACE_TAGS и содержит второй элемент пары.
TRACE_STARTS = (REPORT_MARKER, NOTIFICATION_CLOSING, TASK_ID)
TRACE_TAGS = (("<agent-message", REPORT_MARKER), ("<task-notification", TASK_ID))
FENCE = re.compile(r"( {0,3})(`{3,}|~{3,})")  # ограда блока кода, как в Markdown (CommonMark)


def repo_root() -> str:
    for var in ("CLAUDE_PROJECT_DIR", "GEMINI_PROJECT_DIR"):
        if os.environ.get(var):
            return os.environ[var]
    # scripts/log_prompt.py -> repo root is one level up
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def clean(prompt: str) -> str:
    """Очищенный промпт; при любой ошибке очистки — заглушка, но никогда не исходный текст."""
    try:
        from log_redact import redact_log  # импорт здесь: сломанный модуль — тоже ошибка очистки

        return redact_log(prompt)
    except Exception as exc:
        print(f"log_prompt: redaction error: {type(exc).__name__}", file=sys.stderr)
        return REDACTION_ERROR


def report_ends(lines: List[str]) -> Dict[int, int]:
    """Отчёты субагента: {строка открывающего тега: строка закрывающего}.

    Точный формат: открывающий тег в начале строки; заметки харнесса с отступом; строка-пометка
    без отступа; тело — каждая строка с отступом; закрывающий тег отдельной строкой (после него
    только пробелы и \\r). Строка без отступа в другом месте — не отчёт: сообщение другой сессии
    (без пометки, его пишем), обрывок или пример разработчика. Поэтому отчёт закрывает первый
    закрывающий тег: «последний» съел бы текст разработчика.
    """
    ends: Dict[int, int] = {}
    start = marker = None
    for i, line in enumerate(lines):
        if line.startswith(REPORT_OPENING):
            start, marker = i, None
        elif start is None or line.startswith(REPORT_INDENT):
            continue
        elif marker is None and line.startswith(REPORT_MARKER):
            marker = i
        elif marker is not None and line.rstrip(" \r") == REPORT_CLOSING:
            ends[start] = i
            start = None
        else:
            start = None
    return ends


def notification_ends(lines: List[str], reports: Dict[int, int]) -> Dict[int, int]:
    """Уведомления о фоновых задачах: {строка открывающего тега: строка закрывающего}.

    Точный формат: открывающий тег в начале строки, на следующей — поле task-id; закрывающий тег
    отдельной строкой сразу за строкой, которая кончается закрывающим тегом поля (</usage>,
    </result>...). Строки поля result идут без отступа и могут повторять теги, поэтому
    уведомление закрывает последний такой тег до следующего открывающего — но не через
    строку-ограду после уже найденного конца: строка поля и закрывающий тег в коде разработчика
    ниже уведомления — его пример. Уведомление, внутри которого узнан отчёт, — не уведомление:
    это шапка и хвост из разных примеров разработчика вокруг настоящего отчёта.
    """
    ends: Dict[int, int] = {}
    start, fence_after_end = None, False
    for i, line in enumerate(lines):
        if line.startswith(NOTIFICATION_OPENING) and i + 1 < len(lines) and lines[i + 1].startswith(TASK_ID):
            start, fence_after_end = i, False
        elif start is None:
            continue
        elif line.rstrip(" \r") == NOTIFICATION_CLOSING and FIELD_END.search(lines[i - 1].rstrip(" \r")):
            if not fence_after_end:
                ends[start] = i
        elif start in ends and FENCE.match(line):
            fence_after_end = True
    # Уведомления не пересекаются, поэтому проверка диапазонов линейна.
    return {s: e for s, e in ends.items() if not any(r in reports for r in range(s + 1, e))}


def service_block_ends(lines: List[str]) -> Dict[int, int]:
    """{номер строки открывающего тега: номер строки закрывающего} для блоков точного формата.

    Один проход на вид блока: время линейное.
    """
    reports = report_ends(lines)
    return {**reports, **notification_ends(lines, reports)}


def code_lines(lines: List[str], ends: Dict[int, int]) -> List[bool]:
    """Какие строки лежат в закрытом блоке кода разработчика, считая сами ограды.

    Ограда — как в Markdown: до трёх пробелов отступа, три и больше ` или ~; у ограды из `
    в остатке строки нет `, иначе это код внутри строки. Блок закрывает ограда того же знака,
    не короче открывающей и без текста после неё, с любым отступом до трёх пробелов, как
    в Markdown. Но кодом — защитой от вырезания и проверки на след — считаем только блок, у которого
    отступ закрывающей ограды тот же, что у открывающей: строки отчёта идут с отступом в два
    пробела, и ограда неузнанного отчёта не должна спрятать в «код» его строку-пометку за
    незакрытой оградой разработчика. Ограды считаем только вне служебных блоков: своя строка
    кода в результате уведомления не должна спарить незакрытую ограду разработчика.
    shortcut: если в склейке разных сообщений нечётное число оград, пары сложатся неверно,
    и настоящий блок уйдёт в raw как пример; по формату склейку не отличить — менять,
    когда Claude Code начнёт помечать границы склеенных сообщений.
    """
    inside = [False] * len(lines)
    opened = None  # (отступ, ограда, номер её строки)
    i = 0
    while i < len(lines):
        if i in ends:
            i = ends[i] + 1
            continue
        fence = FENCE.match(lines[i])
        if fence:
            indent, mark = fence.groups()
            rest = lines[i][fence.end():]
            if opened is None:
                if not (mark[0] == "`" and "`" in rest):
                    opened = (indent, mark, i)
            elif mark[0] == opened[1][0] and len(mark) >= len(opened[1]) and not rest.strip(" \t\r"):
                if indent == opened[0]:
                    inside[opened[2]:i + 1] = [True] * (i + 1 - opened[2])
                opened = None
        i += 1
    return inside


def is_trace(line: str) -> bool:
    """Строка похожа на часть служебного блока, не узнанного по точному формату."""
    for part in line.splitlines():  # и по одиночному \r: уведомление с такими переводами строк — тоже след
        text = part.lstrip(" \t﻿")
        if text.startswith(TRACE_STARTS) or any(text.startswith(tag) and inner in text for tag, inner in TRACE_TAGS):
            return True
    return False


def drop_service_blocks(prompt: str) -> str:
    """Промпт без служебных блоков: на месте каждого — строка CUT_BLOCK с числом его строк.

    Пустая строка, если, кроме блоков, ничего не было. UNRECOGNIZED_BLOCK, если вне блоков
    и вне блоков кода осталась строка, похожая на часть блока: отказ закрытым.
    """
    lines = prompt.split("\n")  # не splitlines(): оставшийся текст склеиваем обратно байт в байт
    ends = service_block_ends(lines)
    code = code_lines(lines, ends)
    kept, has_text, i = [], False, 0
    while i < len(lines):
        if i in ends and not code[i]:
            kept.append(CUT_BLOCK.format(ends[i] - i + 1))
            i = ends[i] + 1
            continue
        if not code[i] and is_trace(lines[i]):
            return UNRECOGNIZED_BLOCK
        has_text = has_text or bool(lines[i].strip())
        kept.append(lines[i])
        i += 1
    return "\n".join(kept).strip() if has_text else ""


def main() -> None:
    tool = sys.argv[1] if len(sys.argv) > 1 else "unknown"
    try:
        # Байты, а не sys.stdin.read(): тот на Windows декодирует кодовой страницей ANSI (cp1251).
        # utf-8-sig: с BOM в начале stdin json.loads падал, и промпт пропадал целиком.
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", errors="replace") or "{}")
    except json.JSONDecodeError:
        data = {}
    prompt = (data.get("prompt") or "").strip()
    if tool == "claude-code":  # служебные блоки присылает только Claude Code
        prompt = drop_service_blocks(prompt)
    if not prompt:
        return
    if prompt != UNRECOGNIZED_BLOCK:  # в заглушке чистить нечего
        prompt = clean(prompt)

    now = datetime.datetime.now()
    folder = os.path.join(repo_root(), "ai-log", "raw")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, now.strftime("%Y-%m-%d") + ".md")
    new_file = not os.path.exists(path)

    quoted = "\n".join("> " + line for line in prompt.splitlines())
    # replace: одиночный суррогат из JSON (\ud800) иначе уронил бы запись, и промпт пропал бы
    with open(path, "a", encoding="utf-8", errors="replace") as f:
        if new_file:
            f.write(f"# Raw prompts {now:%Y-%m-%d}\n\n"
                    "Saved automatically by scripts/log_prompt.py. Do not edit.\n\n")
        f.write(f"## {now:%H:%M:%S} · {tool}\n\n{quoted}\n\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        main()
    except Exception as exc:  # never break the user's prompt
        print(f"log_prompt: {exc}", file=sys.stderr)
    print("{}")
    sys.exit(0)
