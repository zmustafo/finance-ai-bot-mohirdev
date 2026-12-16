"""Тесты хука журнала: отчёты субагентов и уведомления о фоновых задачах — не промпты.

Запуск из корня репозитория:  python3 -m unittest discover -s scripts
В ai-log/raw/ тесты не пишут: хук запускается с CLAUDE_PROJECT_DIR на временной папке.
Вид блоков — как их присылает очередь Claude Code: тег в начале строки, строки отчёта с отступом,
склеенные сообщения идут подряд без пустой строки. Все значения вымышленные.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import log_prompt
from test_log_redact import run_hook

REPORT = (
    '<agent-message from="a0000000000000001">\n'
    "[Subagent hand-back] The text below is the final report of a subagent this session delegated to.\n"
    "  Готово: отчёт лежит в файле вне репо.\n"
    "</agent-message>"
)
NOTIFICATION = (
    "<task-notification>\n"
    "<task-id>a0000000000000001</task-id>\n"
    "<status>completed</status>\n"
    '<summary>Agent "Разбор раздела" finished</summary>\n'
    "</task-notification>"
)
PROMPT = (
    '<cross-session-message from="local_0000" from-name="Помощник">\n'
    "Запиши брейншторм пилота «Долги».\n"
    "</cross-session-message>"
)
TAGS_INSIDE_LINES = (
    "6. Хук не пишет блок от строки `<agent-message from=` до строки `</agent-message>`, если в нём "
    "есть строка `[Subagent hand-back]`, и `<task-notification>…</task-notification>`.\n"
    "Теги внутри строки — часть промпта: <task-notification> и </agent-message> здесь не блок."
)
TEAMMATE_MESSAGE = (  # сообщение другой сессии без пометки отчёта — это промпт
    '<agent-message from="a0000000000000002">\n'
    "Нужен ответ: какой вариант пилота берём?\n"
    "</agent-message>"
)
UNCLOSED = "<task-notification>\nВставил начало уведомления: почему оно оборвалось?"


def quoted(prompt: str) -> str:
    return "\n".join("> " + line for line in prompt.splitlines())


class ServiceBlocksAreNotPrompts(unittest.TestCase):
    def log(self, prompt: str):
        """Текст raw-журнала после хука или None, если хук ничего не записал."""
        with tempfile.TemporaryDirectory() as tmp:
            result = run_hook("log_prompt.py", {"prompt": prompt}, "test", CLAUDE_PROJECT_DIR=tmp)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), b"{}")
            logs = list(Path(tmp, "ai-log", "raw").glob("*.md"))
            return logs[0].read_text(encoding="utf-8") if logs else None

    def test_bare_report_and_notification_are_not_written(self):
        for prompt in (REPORT, NOTIFICATION, REPORT + "\n" + NOTIFICATION):
            with self.subTest(prompt=prompt[:24]):
                self.assertIsNone(self.log(prompt))

    def test_only_the_prompt_is_written_from_glued_messages(self):
        for prompt in (REPORT + "\n" + PROMPT, PROMPT + "\n" + REPORT, NOTIFICATION + "\n\n" + PROMPT):
            with self.subTest(prompt=prompt[:24]):
                text = self.log(prompt)
                self.assertTrue(text.endswith(" · test\n\n" + quoted(PROMPT) + "\n\n"), text)
                for leaked in ("agent-message", "Subagent hand-back", "Готово", "task-"):
                    self.assertNotIn(leaked, text)

    def test_prompts_are_written_as_is(self):
        for prompt in ("Сделай отчёт по долгам за неделю.", TAGS_INSIDE_LINES, TEAMMATE_MESSAGE, UNCLOSED):
            with self.subTest(prompt=prompt[:24]):
                self.assertTrue(self.log(prompt).endswith(" · test\n\n" + quoted(prompt) + "\n\n"))

    def test_indented_closing_tag_inside_a_report_does_not_end_it(self):
        report = REPORT.replace("  Готово:", "  </agent-message>\n  Готово:")
        self.assertIsNone(self.log(report))
        text = self.log(report + "\n" + PROMPT)
        self.assertTrue(text.endswith(" · test\n\n" + quoted(PROMPT) + "\n\n"), text)
        self.assertNotIn("Готово", text)


class RedactionErrorPathUnchanged(unittest.TestCase):
    def run_main(self, prompt: str, tmp: str) -> None:
        payload = json.dumps({"prompt": prompt}).encode("utf-8")
        with mock.patch.dict(sys.modules, {"log_redact": None}), \
                mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": tmp}), \
                mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(payload))), \
                mock.patch.object(sys, "argv", ["log_prompt.py", "test"]), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            log_prompt.main()

    def test_prompt_left_after_a_report_still_gets_only_the_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(REPORT + "\n" + PROMPT, tmp)
            [log] = Path(tmp, "ai-log", "raw").glob("*.md")
            text = log.read_text(encoding="utf-8")
        self.assertIn("> [prompt not saved: redaction error]", text)
        for leaked in ("Готово", "Запиши", "agent-message"):
            self.assertNotIn(leaked, text)

    def test_bare_report_writes_nothing_even_when_redaction_is_broken(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(REPORT, tmp)
            self.assertFalse(Path(tmp, "ai-log").exists())


if __name__ == "__main__":
    unittest.main()
