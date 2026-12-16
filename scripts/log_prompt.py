#!/usr/bin/env python3
"""Сохраняет каждый промпт к ИИ в ai-log/raw/ГГГГ-ММ-ДД.md.

Хук «промпт отправлен»: Claude Code (UserPromptSubmit), Codex (UserPromptSubmit)
и Gemini CLI (BeforeAgent). Все три присылают на stdin JSON с полем "prompt".
Перед записью log_redact.redact_log() заменяет секреты и личные данные (ключи,
номера карт, телефоны, e-mail, пути с именем пользователя...) на [REDACTED ...],
чтобы они не попали в git. Если очистка упала, вместо промпта в журнал идёт
строка [prompt not saved: redaction error]. Промпт хук не блокирует: что бы
ни случилось, печатает "{}" и выходит с кодом 0.

Вручную:  echo '{"prompt":"hello"}' | python3 scripts/log_prompt.py claude
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REDACTION_ERROR = "[prompt not saved: redaction error]"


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


def main() -> None:
    tool = sys.argv[1] if len(sys.argv) > 1 else "unknown"
    try:
        # Байты, а не sys.stdin.read(): тот на Windows декодирует кодовой страницей ANSI (cp1251)
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        data = {}
    prompt = (data.get("prompt") or "").strip()
    if not prompt:
        return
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
