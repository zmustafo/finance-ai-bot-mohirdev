"""Тесты хука журнала: отчёты субагентов и уведомления о фоновых задачах — не промпты.

Запуск из корня репозитория:  python3 -m unittest discover -s scripts
В ai-log/raw/ тесты не пишут: хук запускается с CLAUDE_PROJECT_DIR на временной папке.
Вид блоков — как их присылает очередь Claude Code: тег в начале строки, строки отчёта с отступом,
строки поля result уведомления без отступа, склеенные сообщения идут подряд без пустой строки.
Служебные блоки присылает только Claude Code, поэтому хук здесь запускается как claude-code.
Все значения вымышленные.
"""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Optional, Union
from unittest import mock

import log_prompt
from test_log_redact import run_hook

TOOL = "claude-code"
CUT = "[service block not saved: {} lines]"
UNRECOGNIZED = "[prompt not saved: unrecognized service block]"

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
REPORT_OPENING = REPORT.split("\n")[0]
TRUNCATED_REPORT = "\n".join(REPORT.split("\n")[:3])  # с пометкой, без закрывающего тега
TRUNCATED_NOTIFICATION = "\n".join(NOTIFICATION.split("\n")[:3])  # со строкой поля task-id
MARKER_IN_THE_MIDDLE = (  # сообщение другой сессии, где строка с пометкой стоит в середине
    '<agent-message from="a0000000000000002">\n'
    "Вот что вернул субагент:\n"
    "[Subagent hand-back] The text below is the final report of a subagent this session delegated to.\n"
    "Какой вариант берём?\n"
    "</agent-message>"
)
CLOSING_TAG_IN_RESULT = NOTIFICATION.replace(  # 9 строк: строки поля result идут без отступа
    "\n</task-notification>",
    "\n<result>Блок закрывается строкой\n</task-notification>\nХвост результата: находки в файле вне репо.\n"
    "</result>\n</task-notification>",
)
NOTIFICATION_QUOTED_IN_RESULT = NOTIFICATION.replace(
    "\n</task-notification>",
    "\n<result>Пример уведомления:\n" + NOTIFICATION + "\nХвост результата после цитаты.\n</result>\n</task-notification>",
)
CODE_FENCE_IN_RESULT = NOTIFICATION.replace(  # 9 строк, в результате — своя незакрытая строка кода
    "\n</task-notification>", "\n<result>Код:\n```\nx = 1\n</result>\n</task-notification>"
)
TAG_LINES_IN_RESULT = NOTIFICATION.replace(  # в result строка с закрывающим тегом, ниже — с открывающим
    "\n</task-notification>",
    "\n<result>Нашёл склейку. Конец уведомления выглядит так:\n</task-notification>\n"
    "Хвост результата: находки в файле вне репо.\nА начало следующего — так:\n<task-notification>\n"
    "Итог: две находки.\n</result>\n</task-notification>",
)
SECOND_NOTIFICATION = NOTIFICATION.replace("a0000000000000001", "a0000000000000002").replace("Разбор раздела", "Сбор логов")
QUOTED_TAIL = "```\n<usage>total_tokens: 1</usage>\n</task-notification>\n```"  # хвост уведомления в коде разработчика
REPORT_WITH_NOTES = (  # живой вид отчёта с другого устройства: заметки харнесса с отступом над пометкой
    '<agent-message from="a0000000000000003">\n'
    "  <remote-control-device-report/>\n"
    "  Заметка харнесса: текст ниже мог прийти с другого устройства.\n"
    "[Subagent hand-back] The text below is the final report of a subagent this session delegated to.\n"
    "  [harness: заметка о проверке отчёта]\n"
    "  \n"
    "  Готово: отчёт лежит в файле вне репо.\n"
    "</agent-message>"
)
LIVE_NOTIFICATION = (  # живой вид уведомления, 22 строки: поля по порядку, текст поля result экранирован целиком
    "<task-notification>\n"
    "<task-id>a0000000000000004</task-id>\n"
    "<tool-use-id>toolu_00000000000000000000000004</tool-use-id>\n"
    "<output-file>/tmp/claude/tasks/a0000000000000004.output</output-file>\n"
    "<status>completed</status>\n"
    '<summary>Agent "Проверка вида блоков" completed</summary>\n'
    "<result>Проверил вид блоков. Отчёт субагента выглядит так:\n"
    '&lt;agent-message from="a0000000000000005"&gt;\n'
    "[Subagent hand-back] The text below is the final report of a subagent this session delegated to.\n"
    "  Готово: отчёт лежит в файле вне репо.\n"
    "&lt;/agent-message&gt;\n"
    "А уведомление — так:\n"
    "&lt;task-notification&gt;\n"
    "&lt;task-id&gt;a0000000000000006&lt;/task-id&gt;\n"
    "&lt;status&gt;completed&lt;/status&gt;\n"
    "&lt;/task-notification&gt; — так оно кончается.\n"
    "Хвост результата: вид A &amp; B совпал, находок нет.</result>\n"
    "<diagnostics>предупреждений нет</diagnostics>\n"
    "<usage>total_tokens: 100\n"
    "tool_uses: 1\n"
    "duration_ms: 1000</usage>\n"
    "</task-notification>"
)
OFF_FORMAT = {  # блоки с отклонением от точного формата: ни один не должен попасть в raw
    "атрибут перед from": REPORT.replace("<agent-message from=", '<agent-message id="1" from='),
    "два пробела перед from": REPORT.replace("<agent-message from=", "<agent-message  from="),
    "тег без атрибутов": REPORT.replace(REPORT_OPENING, "<agent-message>"),
    "открывающий тег с отступом": "  " + REPORT,
    "пометка с отступом": REPORT.replace("\n[Subagent", "\n  [Subagent"),
    "пометка на строке тега": REPORT.replace('">\n[Subagent', '"> [Subagent'),
    "строка отчёта без отступа": REPORT.replace("\n  Готово", "\nГотово"),
    "пробел перед закрывающим тегом": REPORT.replace("\n</agent-message>", "\n </agent-message>"),
    "отступ у закрывающего тега": NOTIFICATION.replace("\n</task-notification>", "\n\t</task-notification>"),
    "закрывающий тег на строке со следующим текстом": REPORT + "Что это значит?",
    "закрывающий тег в конце строки поля usage": NOTIFICATION.replace(
        "\n</task-notification>", "\n<usage>total_tokens: 100\ntool_uses: 1</usage></task-notification>"
    ),
    "переводы строк только \\r": NOTIFICATION.replace("\n", "\r"),
    "BOM перед тегом": "﻿" + NOTIFICATION,
    "атрибут у тега уведомления": NOTIFICATION.replace("<task-notification>", '<task-notification id="1">'),
}
# Что из блоков выше не должно попасть в raw ни при каком исходе.
LEAKS = ("agent-message", "Subagent hand-back", "Готово", "task-", "Разбор раздела", "Хвост")


def quoted(prompt: str) -> str:
    return "\n".join("> " + line for line in prompt.splitlines())


class ServiceBlocksAreNotPrompts(unittest.TestCase):
    def log(self, prompt: Union[str, bytes], tool: str = TOOL) -> Optional[str]:
        """Текст raw-журнала после хука или None, если хук ничего не записал.

        Байты уходят на stdin как есть: так проверяется BOM перед JSON.
        """
        payload = prompt if isinstance(prompt, bytes) else {"prompt": prompt}
        with tempfile.TemporaryDirectory() as tmp:
            result = run_hook("log_prompt.py", payload, tool, CLAUDE_PROJECT_DIR=tmp)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), b"{}")
            logs = list(Path(tmp, "ai-log", "raw").glob("*.md"))
            return logs[0].read_text(encoding="utf-8") if logs else None

    def assertWritten(self, prompt: Union[str, bytes], expected: str, tool: str = TOOL) -> str:
        text = self.log(prompt, tool)
        self.assertIsNotNone(text, "хук ничего не записал")
        self.assertTrue(text.endswith(f" · {tool}\n\n{quoted(expected)}\n\n"), text)
        return text

    def test_bare_report_and_notification_are_not_written(self):
        for prompt in (REPORT, NOTIFICATION, REPORT + "\n" + NOTIFICATION):
            with self.subTest(prompt=prompt[:24]):
                self.assertIsNone(self.log(prompt))

    def test_glued_blocks_are_cut_and_the_cut_is_visible(self):
        cases = {
            REPORT + "\n" + PROMPT: CUT.format(4) + "\n" + PROMPT,
            PROMPT + "\n" + REPORT: PROMPT + "\n" + CUT.format(4),
            NOTIFICATION + "\n\n" + PROMPT: CUT.format(5) + "\n\n" + PROMPT,
            (REPORT + "\n" + PROMPT).replace("\n", "\r\n"): CUT.format(4) + "\n" + PROMPT,
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt[:24]):
                self.assertWritten(prompt, expected)

    def test_prompts_are_written_as_is(self):
        for prompt in ("Сделай отчёт по долгам за неделю.", TAGS_INSIDE_LINES, TEAMMATE_MESSAGE, UNCLOSED,
                       TAGS_INSIDE_LINES.replace("\n", "\r\n"), UNCLOSED.replace("\n", "\r\n")):
            with self.subTest(prompt=prompt[:24]):
                self.assertWritten(prompt, prompt)

    def test_indented_closing_tag_inside_a_report_does_not_end_it(self):
        report = REPORT.replace("  Готово:", "  </agent-message>\n  Готово:")
        self.assertIsNone(self.log(report))
        self.assertWritten(report + "\n" + PROMPT, CUT.format(5) + "\n" + PROMPT)

    def test_developer_text_around_a_real_block_is_kept(self):
        # Строка разработчика начинается с открывающего тега без пары, а ниже — настоящий блок;
        # блок, вставленный целиком, вырезан, но не молча.
        question = "Что значит строка\n" + REPORT_OPENING + "\nв логе? Объясни подробно\n"
        tag_first = "<task-notification>\nОткуда этот тег и что он значит?\n"
        cases = {
            question + REPORT: question + CUT.format(4),
            tag_first + NOTIFICATION: tag_first + CUT.format(5),
            "Вот что пришло:\n" + NOTIFICATION + "\nЧто это значит?": "Вот что пришло:\n" + CUT.format(5) + "\nЧто это значит?",
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt[:24]):
                self.assertWritten(prompt, expected)

    def test_unrecognized_blocks_give_a_placeholder(self):
        # Отказ закрытым: обрывок отчёта или уведомления, переводы строк только \r, пометка не на своём месте.
        for prompt in (TRUNCATED_REPORT + "\nТекст разработчика\n" + REPORT, TRUNCATED_REPORT,
                       PROMPT + "\n" + TRUNCATED_NOTIFICATION, NOTIFICATION.replace("\n", "\r"),
                       PROMPT + "\n" + NOTIFICATION.replace("\n", "\r"), MARKER_IN_THE_MIDDLE):
            with self.subTest(prompt=prompt[:24]):
                self.assertWritten(prompt, UNRECOGNIZED)

    def test_blocks_off_the_exact_format_do_not_leak(self):
        for name, block in OFF_FORMAT.items():
            with self.subTest(name):
                text = self.log(PROMPT + "\n" + block)
                self.assertIsNotNone(text, "хук ничего не записал")
                for leaked in LEAKS:
                    self.assertNotIn(leaked, text)
                self.assertTrue(UNRECOGNIZED in text or "[service block not saved:" in text, text)

    def test_notification_result_does_not_leak(self):
        # Строка с закрывающим тегом в поле result не закрывает уведомление.
        self.assertWritten(PROMPT + "\n" + CLOSING_TAG_IN_RESULT, PROMPT + "\n" + CUT.format(9))
        # Цитата целого уведомления в result: достаточно, чтобы из уведомления ничего не попало в raw.
        text = self.log(PROMPT + "\n" + NOTIFICATION_QUOTED_IN_RESULT)
        self.assertIsNotNone(text, "хук ничего не записал")
        for leaked in LEAKS:
            self.assertNotIn(leaked, text)

    def test_blocks_inside_a_closed_code_block_are_the_developers_example(self):
        for fence in ("```", "~~~"):
            for block in (REPORT, NOTIFICATION):
                prompt = f"Пример блока:\n{fence}\n{block}\n{fence}\nЧто в нём главное?"
                with self.subTest(fence=fence, block=block[:12]):
                    self.assertWritten(prompt, prompt)

    def test_unclosed_code_fence_does_not_hide_a_real_block(self):
        # Незакрытая строка кода разработчика не спаривается со строкой кода из результата блока.
        head = "Вот код:\n```python\nprint(1)\n"
        self.assertWritten(head + CODE_FENCE_IN_RESULT, head + CUT.format(9))

    def test_filter_runs_only_for_claude_code(self):
        # Codex и Gemini CLI служебных блоков не присылают: такой текст у них — вставка разработчика.
        for tool in ("codex", "gemini"):
            for prompt in (REPORT + "\n" + PROMPT, NOTIFICATION, PROMPT + "\n" + NOTIFICATION.replace("\n", "\r")):
                with self.subTest(tool=tool, prompt=prompt[:24]):
                    self.assertWritten(prompt, prompt, tool)

    def test_bom_before_json_keeps_the_prompt(self):
        prompt = "Сделай отчёт по долгам за неделю."
        payload = b"\xef\xbb\xbf" + json.dumps({"prompt": prompt}, ensure_ascii=False).encode("utf-8")
        self.assertWritten(payload, prompt)

    # Находки независимой проверки правки: N1–N4, N6 (средние) и N5 на живом образце.
    def test_tag_lines_inside_the_result_do_not_split_the_notification(self):
        # N1: строка с открывающим тегом в result не начинает новое уведомление — и в коде внутри result тоже.
        fenced = NOTIFICATION.replace(
            "\n</task-notification>",
            "\n<result>Конец и начало уведомления:\n```\n</task-notification>\nХвост результата: находки в файле вне репо.\n"
            "<task-notification>\n```\nИтог: две находки.\n</result>\n</task-notification>",
        )
        for block in (TAG_LINES_IN_RESULT, fenced):
            with self.subTest(fenced=block is fenced):
                self.assertIsNone(self.log(block))
                self.assertWritten(PROMPT + "\n" + block, PROMPT + "\n" + CUT.format(len(block.split("\n"))))

    def test_inline_code_with_three_backticks_is_not_a_fence(self):
        # N2: «```npm test```» в строке — код внутри строки, а не ограда: с оградой ниже он не спаривается.
        head, tail = "```npm test``` падает, что делать?\n", "\nВот лог:\n```\nERROR: 1 failed\n```"
        for block in (NOTIFICATION, REPORT):
            with self.subTest(block=block[:12]):
                self.assertWritten(head + block + tail, head + CUT.format(len(block.split("\n"))) + tail)

    def test_closing_tag_in_the_developers_code_does_not_extend_the_notification(self):
        # N3: строка с закрывающим тегом в закрытом коде разработчика ниже уведомления — его пример.
        for tail in ("\nЧто значит строка\n```\n</task-notification>\n```\nв конце уведомления?",
                     "\nЭто нормально?\n```\n<result>Блок закрывается строкой\n</task-notification>\nХвост\n```"):
            with self.subTest(tail=tail[:16]):
                self.assertWritten(NOTIFICATION + tail, CUT.format(5) + tail)

    def test_examples_in_code_do_not_join_around_a_real_block(self):
        # N4: начало блока в одном примере и конец в другом не образуют «блок» вокруг настоящего.
        head1 = "Начало уведомления:\n```\n<task-notification>\n<task-id>x</task-id>\n```\n"
        tail1 = "\nА конец:\n```\n</task-notification>\n```"
        head2 = "Начало отчёта:\n```\n" + REPORT_OPENING + "\n[Subagent hand-back] пример\n```\n"
        tail2 = "\nА конец:\n```\n</agent-message>\n```"
        middle3, tail3 = "\nПример:\n```\n</task-notification>\n```\n", "\nИ ещё:\n```\nx\n```"
        cases = {
            head1 + REPORT + tail1: head1 + CUT.format(4) + tail1,
            head2 + NOTIFICATION + tail2: head2 + CUT.format(5) + tail2,
            NOTIFICATION + middle3 + REPORT + tail3: CUT.format(5) + middle3 + CUT.format(4) + tail3,
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt[:16]):
                self.assertWritten(prompt, expected)

    def test_fences_follow_markdown(self):
        # N6: ограду из четырёх знаков три не закрывают; ограда с отступом до трёх пробелов — тоже ограда.
        for prompt in (
            "Ответ в Markdown:\n````\n```\n" + NOTIFICATION + "\n```\n````\nКак его прочитать?",
            "Шаги:\n1. Пришло такое уведомление:\n   ```\n   <task-notification>\n   <task-id>x</task-id>\n"
            "   </task-notification>\n   ```\n2. Почему хук его не вырезал?",
            "Пример:\n  ```\n  [Subagent hand-back] The text below is the final report.\n  ```\nЧто это?",
        ):
            with self.subTest(prompt=prompt[:16]):
                self.assertWritten(prompt, prompt)

    def test_fence_inside_an_unrecognized_report_does_not_close_the_developers_fence(self):
        # Строки отчёта идут с отступом: их ограда не закрывает незакрытую ограду разработчика без отступа,
        # иначе пометка неузнанного отчёта оказалась бы «в коде», а сам отчёт ушёл бы в raw.
        report = (REPORT_OPENING + "\n[Subagent hand-back] The text below is the final report.\n"
                  "  Пример:\n  ```\n  x = 1\n  ```\nГотово: строка без отступа.\n</agent-message>")
        self.assertWritten("Вот код:\n```python\nprint(1)\n" + report, UNRECOGNIZED)

    # Повторная проверка: M2 (хвост уведомления в коде разработчика), M3 (ограда с другим отступом).
    def test_quoted_notification_tail_in_code_does_not_extend_the_notification(self):
        # Строка поля и закрывающий тег в коде разработчика ниже уведомления — его пример, а не конец уведомления.
        tail = "\nИ ещё:\n```\nx\n```"
        cases = {
            NOTIFICATION + "\nПочему хвост такой?\n" + QUOTED_TAIL + "\nЭто нормально?":
                CUT.format(5) + "\nПочему хвост такой?\n" + QUOTED_TAIL + "\nЭто нормально?",
            NOTIFICATION + "\nПример:\n" + QUOTED_TAIL + "\n" + REPORT + tail:
                CUT.format(5) + "\nПример:\n" + QUOTED_TAIL + "\n" + CUT.format(4) + tail,
            NOTIFICATION + "\nПример:\n" + QUOTED_TAIL + "\n" + SECOND_NOTIFICATION + tail:
                CUT.format(5) + "\nПример:\n" + QUOTED_TAIL + "\n" + CUT.format(5) + tail,
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt[-24:]):
                self.assertWritten(prompt, expected)

    def test_notification_example_split_around_a_report_is_not_a_block(self):
        # Шапка уведомления в одном примере и хвост в другом не образуют уведомление вокруг настоящего отчёта.
        head = "Начало уведомления:\n```\n<task-notification>\n<task-id>x</task-id>\n```\n"
        tail = "\nА конец:\n" + QUOTED_TAIL
        self.assertWritten(head + REPORT + tail, head + CUT.format(4) + tail)

    def test_fence_with_another_indent_closes_the_block_as_in_markdown(self):
        # Блок кода закрывает ограда с другим отступом; такой блок не защищает строки, но и не спаривается дальше.
        head, tail = "Код:\n  ```\n  x = 1\n```\n", "\nЛог:\n  ```\n  ERROR\n  ```"
        for block in (NOTIFICATION, REPORT):
            with self.subTest(block=block[:12]):
                self.assertWritten(head + block + tail, head + CUT.format(len(block.split("\n"))) + tail)

    def test_report_with_harness_notes_above_the_marker_is_cut(self):
        # N5 на живом образце: заметки харнесса с отступом над строкой-пометкой — часть отчёта.
        self.assertIsNone(self.log(REPORT_WITH_NOTES))
        self.assertWritten(PROMPT + "\n" + REPORT_WITH_NOTES, PROMPT + "\n" + CUT.format(8))

    def test_live_notification_with_an_escaped_result_is_cut(self):
        # Живой вид уведомления: строки поля result экранированы и повторяют теги обоих блоков, одна
        # начинается с экранированного закрывающего тега; уведомление закрывает только настоящий тег.
        self.assertIsNone(self.log(LIVE_NOTIFICATION))
        before, after = "Проверка закончилась, уведомление ниже.\n", "\nЗапиши итог в журнал."
        text = self.assertWritten(before + LIVE_NOTIFICATION + after, before + CUT.format(22) + after)
        self.assertNotIn(UNRECOGNIZED, text)
        for line in LIVE_NOTIFICATION.split("\n"):
            self.assertNotIn(line, text)


class CuttingTimeIsLinear(unittest.TestCase):
    def test_one_megabyte_of_repeated_tags_takes_under_a_second(self):
        # Замеряем функцию, а не весь хук: очистка log_redact на 1 МБ сама идёт до 1,4 с.
        # Без subTest: на квадратичном коде первый же тег идёт десятки секунд, дальше ждать незачем.
        pieces = ('<agent-message from="a">\n', "<task-notification>\n",
                  '<agent-message from="a">\n[Subagent hand-back]\n', "<task-notification>\n</task-notification>\n",
                  "[Subagent hand-back]\n", "</agent-message>\n", "<task-id>a</task-id>\n", "</task-notification>\n",
                  "```\n", "~~~\n", "<task-notification>\r<task-id>a</task-id>\r",
                  '<agent-message from="a">\n  x\n', "<task-notification>\n<task-id>a</task-id>\n</result>\n</task-notification>\n",
                  "````\n   ```\n", "```x```\n")
        for piece in pieces:
            text = piece * (1_000_000 // len(piece))
            started = time.perf_counter()
            log_prompt.drop_service_blocks(text)
            self.assertLess(time.perf_counter() - started, 1.0, repr(piece))


class RedactionErrorPathUnchanged(unittest.TestCase):
    def run_main(self, prompt: str, tmp: str) -> None:
        payload = json.dumps({"prompt": prompt}).encode("utf-8")
        with mock.patch.dict(sys.modules, {"log_redact": None}), \
                mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": tmp}), \
                mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(payload))), \
                mock.patch.object(sys, "argv", ["log_prompt.py", TOOL]), \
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

    def test_unrecognized_block_is_not_sent_to_redaction(self):
        # Своя заглушка, clean() не вызывается: иначе при сломанной очистке здесь была бы её заглушка.
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(PROMPT + "\n" + TRUNCATED_REPORT, tmp)
            [log] = Path(tmp, "ai-log", "raw").glob("*.md")
            text = log.read_text(encoding="utf-8")
        self.assertIn("> " + UNRECOGNIZED, text)
        self.assertNotIn("redaction error", text)


if __name__ == "__main__":
    unittest.main()
