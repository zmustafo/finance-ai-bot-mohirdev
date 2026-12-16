"""Тесты очистки журнала промптов (log_redact.py) и кодировки хуков.

Запуск из корня репозитория:  python3 -m unittest discover -s scripts
Все значения вымышленные. Строки в формате настоящих ключей собираются из частей
во время выполнения, иначе security_check.py заблокирует запись этого файла.
В ai-log/raw/ тесты не пишут: хук запускается с CLAUDE_PROJECT_DIR на временной папке.
"""
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import log_prompt
from log_redact import CARD_LABEL, luhn_ok, redact_log
from secrets_patterns import find_secret

SCRIPTS = Path(__file__).resolve().parent
BEGIN_KEY = "-----BEGIN " + "PRIVATE KEY-----"
END_KEY = "-----END " + "PRIVATE KEY-----"
FAKE_ANTHROPIC_KEY = "sk-" + "ant-" + "a" * 30
PERSONAL = (
    "Иван: карта 4111 1111 1111 1111, тел +998 90 123 45 67, почта ivan@example.com, "
    "user_id=123456789, IP 203.0.113.7, путь C:\\Users\\ivan\\AI"
)


def with_check_digit(body: str) -> str:
    """Дописать к вымышленному номеру контрольную цифру Луна."""
    return next(body + d for d in "0123456789" if luhn_ok(body + d))


def run_hook(script: str, payload, *args: str, **env: str) -> subprocess.CompletedProcess:
    """Запустить хук так, будто система в cp1251 и режим UTF-8 выключен."""
    data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    full_env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1251", **env}
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        input=data,
        capture_output=True,
        env=full_env,
        timeout=60,
    )


class RedactSecrets(unittest.TestCase):
    def test_private_key_block_is_removed_whole(self):
        text = f"ключ:\n{BEGIN_KEY}\nMIIEvFAKEFAKE\nAAAAfakebody==\n{END_KEY}\nконец"
        self.assertEqual(redact_log(text), "ключ:\n[REDACTED private key]\nконец")

    def test_private_key_without_end_is_removed_to_the_end(self):
        text = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEFAKE"
        self.assertEqual(redact_log("вот " + text), "вот [REDACTED private key]")

    def test_database_url_credentials(self):
        self.assertEqual(
            redact_log("DATABASE_URL=postgresql+asyncpg://finbot:Fake-Pass_42@db.example.com:5432/finance"),
            "DATABASE_URL=postgresql+asyncpg://[REDACTED credentials]@db.example.com:5432/finance",
        )
        self.assertEqual(
            redact_log("redis://:p@ss@localhost:6379/0"), "redis://[REDACTED credentials]@localhost:6379/0"
        )

    def test_secret_variable_value_goes_name_stays(self):
        cases = {
            "ADMIN_SLUG=x7k2-fake-slug": "ADMIN_SLUG=[REDACTED secret value]",
            "ADMIN_SLUG = abc123": "ADMIN_SLUG = [REDACTED secret value]",
            '"DB_PASSWORD": "hunter2-fake"': '"DB_PASSWORD": "[REDACTED secret value]"',
            "ANTHROPIC_API_KEY: fake-value-123": "ANTHROPIC_API_KEY: [REDACTED secret value]",
            "JWT_SECRET = 'fake secret'": "JWT_SECRET = '[REDACTED secret value]'",
            '{"password": "hunter2-fake", "api_key": "abcd1234"}':
                '{"password": "[REDACTED secret value]", "api_key": "[REDACTED secret value]"}',
            "export password=hunter2": "export password=[REDACTED secret value]",
            "password: hunter2": "password: [REDACTED secret value]",
            "x-api-key: abc123": "x-api-key: [REDACTED secret value]",
            "API_KEY=abc,def": "API_KEY=[REDACTED secret value]",
            "TOKEN=abc;def": "TOKEN=[REDACTED secret value]",
            "ADMIN_SLUG=abc, дальше": "ADMIN_SLUG=[REDACTED secret value], дальше",
            "apiKey: abc123": "apiKey: [REDACTED secret value]",
            '"secretKey": "x1"': '"secretKey": "[REDACTED secret value]"',
            "?keyboard=1&api_key=abc123": "?keyboard=1&api_key=[REDACTED secret value]",
            "MAX_TOKENS=1024": "MAX_TOKENS=[REDACTED secret value]",  # по условию: имя содержит TOKEN
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(redact_log(text), expected)

    def test_placeholders_empty_values_and_code_stay(self):
        for text in (
            "BOT_TOKEN=<your-token>", "заполни ADMIN_SLUG= в .env", "primary_key=True", "bot_token: str",
            "SECRET_KEY: str = Field()", "KEY: Dict[str, int]", "key=lambda x: x[1]",
            "bot_token: Optional[str] = None", "resize_keyboard=True", "token: string",
            "max_tokens=1024", "tokens: 1500", "keyboard=ReplyKeyboardMarkup(resize_keyboard=True)",
        ):
            with self.subTest(text=text):
                self.assertEqual(redact_log(text), text)

    def test_fernet_key(self):
        key = base64.urlsafe_b64encode(bytes(range(32))).decode()  # вымышленный ключ
        self.assertEqual(redact_log(f"fernet {key} ok"), "fernet [REDACTED Fernet key] ok")

    def test_telegram_init_data_whole(self):
        init = "query_id=AAFAKE0000&user=%7B%22id%22%3A123456789%7D&auth_date=1700000000&hash=" + "ab" * 32
        self.assertEqual(redact_log(f"initData: {init} конец"), "initData: [REDACTED Telegram initData] конец")
        encoded = "tgWebAppData=query_id%3DAAFAKE%26auth_date%3D1700000000%26hash%3D" + "cd" * 32
        self.assertEqual(redact_log(encoded), "[REDACTED Telegram initData]")

    def test_telegram_init_data_hash_when_decoded_or_json(self):
        sig = "cd" * 32
        unsafe = f'{{"auth_date": "1700000000", "hash": "{sig}"}}'
        self.assertEqual(
            redact_log(unsafe), '{"auth_date": "1700000000", "hash": "[REDACTED Telegram initData hash]"}'
        )
        decoded = redact_log(f'query_id=AAH user={{"id": 123456789}} auth_date=1700000000 hash={sig}')
        self.assertNotIn(sig, decoded)
        self.assertNotIn("123456789", decoded)

    def test_yandex_cloud_api_key(self):
        key = "AQVN" + "fakeYandexKey" + "0" * 23
        self.assertEqual(redact_log(f"Api-Key {key}"), "Api-Key [REDACTED Yandex Cloud API key]")

    def test_known_api_key_formats_still_redacted(self):
        self.assertEqual(redact_log(f"ключ {FAKE_ANTHROPIC_KEY}"), "ключ [REDACTED Anthropic API key]")


class RedactPersonalData(unittest.TestCase):
    def test_cards_with_valid_luhn(self):
        for card in ("4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111",
                     "5555 5555 5555 4444", "3782 822463 10005"):
            with self.subTest(card=card):
                self.assertEqual(redact_log(f"карта {card}."), f"карта {CARD_LABEL}.")

    def test_uzcard_and_humo_always_even_without_luhn(self):
        for card in ("8600 1234 5678 9013", "9860123456789013", "8600  1234  5678  9013",
                     "8600 12345678 9013", "8600\u00a01234\u00a05678\u00a09013",
                     "8600  1234 5678 9013", "8600\n1234 5678 9013"):
            with self.subTest(card=card):
                self.assertFalse(luhn_ok("".join(ch for ch in card if ch.isdigit())))  # проверяем «всегда»
                self.assertEqual(redact_log(f"карта {card}"), f"карта {CARD_LABEL}")

    def test_card_inside_other_groups(self):
        unionpay_like = with_check_digit("622126123456789012")  # 19 цифр, разбивка 6-13
        cases = {
            "4111 1111 1111 1111 2026": f"{CARD_LABEL} 2026",
            "4111 1111 1111 1111 5555 5555 5555 4444": f"{CARD_LABEL} {CARD_LABEL}",
            "card_8600123456789013": f"card_{CARD_LABEL}",
            f"{unionpay_like[:6]} {unionpay_like[6:]}": CARD_LABEL,
            "1500 4222222222222": f"1500 {CARD_LABEL}",  # 13-значная Visa сразу после суммы
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(redact_log(text), expected)

    def test_other_numbers_failing_luhn_stay(self):
        for text in ("4111 1111 1111 1112", "1234567890123"):
            with self.subTest(text=text):
                self.assertFalse(luhn_ok(text.replace(" ", "")))
                self.assertEqual(redact_log(text), text)

    def test_uzbek_phones(self):
        for phone in ("+998 90 123 45 67", "+998(90)123-45-67", "998901234567", "+998 (90) 123-45-67",
                      "+998\u00a090\u00a0123\u00a045\u00a067", "+998 ( 90 ) 123 45 67"):
            with self.subTest(phone=phone):
                self.assertEqual(redact_log(f"тел {phone}"), "тел [REDACTED phone]")

    def test_email(self):
        for email in ("ivan.petrov@example.com", "вася@example.com", "ivan@sub_domain.example.com"):
            with self.subTest(email=email):
                self.assertEqual(redact_log(f"пиши на {email}."), "пиши на [REDACTED email].")

    def test_telegram_id_only_next_to_the_words(self):
        cases = {
            "user_id=123456789": "user_id=[REDACTED Telegram ID]",
            "chat_id: -1001234567890": "chat_id: [REDACTED Telegram ID]",
            "OWNER_TELEGRAM_ID=123456789": "OWNER_TELEGRAM_ID=[REDACTED Telegram ID]",
            "telegram_id — 123456789": "telegram_id — [REDACTED Telegram ID]",
            '"id": 123456789': '"id": [REDACTED Telegram ID]',
            "tg://user?id=123456789": "tg://user?id=[REDACTED Telegram ID]",
            "message_id=123456789": "message_id=123456789",
            "заказ 123456789": "заказ 123456789",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(redact_log(text), expected)

    def test_ip_addresses_except_local(self):
        self.assertEqual(
            redact_log("сервер 203.0.113.7 и 198.51.100.23:8000"), "сервер [REDACTED IP] и [REDACTED IP]:8000"
        )
        self.assertEqual(redact_log("127.0.0.1 и 0.0.0.0"), "127.0.0.1 и 0.0.0.0")

    def test_paths_with_user_name(self):
        cases = {
            r"C:\Users\ivan\AI\bot": r"C:\Users\<user>\AI\bot",
            "C:/Users/ivan/AI": "C:/Users/<user>/AI",
            r"C:\\Users\\ivan\\AI": r"C:\\Users\\<user>\\AI",
            "/c/Users/ivan/AI": "/c/Users/<user>/AI",
            "/home/ivan/bot": "/home/<user>/bot",
            "/Users/ivan/bot": "/Users/<user>/bot",
            r"C:\Users\Ivan Petrov\AI": r"C:\Users\<user>\AI",
            r"C:\Users\Иван Петров\AI": r"C:\Users\<user>\AI",
            r'"C:\Users\Ivan Petrov"': r'"C:\Users\<user>"',
            r"\\wsl$\Ubuntu\home\ivan": r"\\wsl$\Ubuntu\home\<user>",
            r"в C:\Users\ivan и дальше": r"в C:\Users\<user> и дальше",
            r"заглушка C:\Users\<имя>": r"заглушка C:\Users\<имя>",
            "https://example.com/home/page": "https://example.com/home/page",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(redact_log(text), expected)


class KeepHarmless(unittest.TestCase):
    SAFE = (
        "Сумма 1500000 и 150000000 сум, 1 500 000 сум; даты 2026-12-17 2026-12-18 и 17.12.2026 00:39; "
        "коммит 9c9a3e90324f56fd7e48e660cc038d15ec9d13d5 (5fe5cb0); версии 0.9.0 и v0.9.0; "
        "адреса 127.0.0.1, 0.0.0.0 и localhost:8000"
    )

    def test_harmless_values_stay(self):
        self.assertEqual(redact_log(self.SAFE), self.SAFE)

    def test_redaction_is_idempotent(self):
        once = redact_log(PERSONAL + " " + FAKE_ANTHROPIC_KEY + " ADMIN_SLUG=abc password: x1")
        self.assertEqual(redact_log(once), once)

    def test_long_input_is_fast(self):
        # хук работает на каждом промпте: регулярка с перебором повесила бы отправку
        blob = " ".join([
            "a.b+c-d%e_" * 30000, "a.a" * 50000, "ab+cd/ef" * 20000, "1" * 50000,
            "KEY_" * 25000, "MONKEY_" * 14000, "key" * 33000, "8600 " * 20000,
            "keys=" * 20000, "api_key=" * 12000, "hash=" * 20000, "1234 " * 20000,
        ])
        start = time.perf_counter()
        redact_log(blob)
        self.assertLess(time.perf_counter() - start, 2.0)


class SecurityCheckUnaffected(unittest.TestCase):
    def test_personal_data_is_not_a_secret_for_find_secret(self):
        self.assertIsNone(find_secret(PERSONAL))

    def test_security_check_does_not_use_log_redact(self):
        self.assertNotIn("log_redact", (SCRIPTS / "security_check.py").read_text(encoding="utf-8"))

    def test_security_check_does_not_block_personal_data(self):
        result = run_hook("security_check.py", {"tool_input": {"file_path": "bot/handlers.py", "content": PERSONAL}})
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))


class HookEncoding(unittest.TestCase):
    def read_log(self, payload) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_hook("log_prompt.py", payload, "test", CLAUDE_PROJECT_DIR=tmp)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), b"{}")
            [log] = Path(tmp, "ai-log", "raw").glob("*.md")
            return log.read_text(encoding="utf-8")

    def test_log_prompt_writes_utf8_and_redacts(self):
        text = self.read_log({"prompt": PERSONAL})
        self.assertIn(f"> Иван: карта {CARD_LABEL}, тел [REDACTED phone]", text)
        self.assertIn(r"путь C:\Users\<user>\AI", text)
        for leaked in ("4111", "123 45 67", "ivan@", "123456789", "203.0.113.7", r"Users\ivan"):
            self.assertNotIn(leaked, text)

    def test_lone_surrogate_does_not_lose_the_prompt(self):
        text = self.read_log(b'{"prompt": "hi \\ud800 ivan@example.com"}')
        self.assertIn("> hi ? [REDACTED email]", text)

    def test_security_check_reads_utf8_and_still_blocks(self):
        payload = {"tool_input": {"file_path": "oʻzbek_Иван.py", "content": f"Иван {FAKE_ANTHROPIC_KEY}"}}
        result = run_hook("security_check.py", payload)
        self.assertEqual(result.returncode, 2)
        self.assertIn("oʻzbek_Иван.py", result.stderr.decode("utf-8"))

    def test_docs_check_hook_reads_utf8(self):
        result = run_hook("docs_check.py", {"tool_input": {"command": "echo Иван"}}, "--hook")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), b"{}")


class LogPromptRedactionFailure(unittest.TestCase):
    def run_main(self, tmp: str) -> str:
        payload = json.dumps({"prompt": "Иван: карта 4111 1111 1111 1111"}).encode("utf-8")
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": tmp}), \
                mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(payload))), \
                mock.patch.object(sys, "argv", ["log_prompt.py", "test"]), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            log_prompt.main()
        [log] = Path(tmp, "ai-log", "raw").glob("*.md")
        return log.read_text(encoding="utf-8")

    def assert_placeholder_only(self, text: str) -> None:
        self.assertIn("> [prompt not saved: redaction error]", text)
        self.assertNotIn("4111", text)
        self.assertNotIn("Иван", text)

    def test_exception_in_redaction(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("log_redact.redact_log", side_effect=RuntimeError("boom")):
            self.assert_placeholder_only(self.run_main(tmp))

    def test_broken_redaction_module(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, {"log_redact": None}):
            self.assert_placeholder_only(self.run_main(tmp))


if __name__ == "__main__":
    unittest.main()
