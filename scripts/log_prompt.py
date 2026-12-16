#!/usr/bin/env python3
"""Save every prompt you send to the AI into ai-log/raw/YYYY-MM-DD.md.

Runs as a "prompt submitted" hook in Claude Code (UserPromptSubmit),
Codex (UserPromptSubmit) and Gemini CLI (BeforeAgent). All three send a JSON
object on stdin with a "prompt" field. Anything that looks like an API key
is replaced with [REDACTED ...] so it never reaches git. The script never
blocks your prompt: whatever happens, it prints "{}" and exits 0.

Usage (by hand):  echo '{"prompt":"hello"}' | python3 scripts/log_prompt.py claude
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secrets_patterns import redact  # noqa: E402


def repo_root() -> str:
    for var in ("CLAUDE_PROJECT_DIR", "GEMINI_PROJECT_DIR"):
        if os.environ.get(var):
            return os.environ[var]
    # scripts/log_prompt.py -> repo root is one level up
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    tool = sys.argv[1] if len(sys.argv) > 1 else "unknown"
    try:
        # Байты, а не sys.stdin.read(): тот на Windows декодирует кодовой страницей ANSI (cp1251)
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        data = {}
    prompt = redact((data.get("prompt") or "").strip())
    if not prompt:
        return

    now = datetime.datetime.now()
    folder = os.path.join(repo_root(), "ai-log", "raw")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, now.strftime("%Y-%m-%d") + ".md")
    new_file = not os.path.exists(path)

    quoted = "\n".join("> " + line for line in prompt.splitlines())
    with open(path, "a", encoding="utf-8") as f:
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
