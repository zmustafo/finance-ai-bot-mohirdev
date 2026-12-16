"""Shared patterns for things that look like real secrets (used by the hooks)."""
import re

PATTERNS = [
    ("Anthropic API key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_\-]{20,}")),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_\-]{30,}")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Stripe live key", re.compile(r"\b[rs]k_live_[A-Za-z0-9]{20,}")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
]

# Frontend env prefixes that get bundled into the browser + a secret-ish name.
PUBLIC_SECRET_VAR = re.compile(
    r"(?:NEXT_PUBLIC_|VITE_|REACT_APP_|VUE_APP_|EXPO_PUBLIC_|GATSBY_|PUBLIC_)[A-Z0-9_]*"
    r"(?:SECRET|API_?KEY|PRIVATE|TOKEN|PASSWORD|SERVICE_ROLE)",
    re.IGNORECASE,
)


def find_secret(text: str):
    """Return the label of the first secret-looking string in text, or None."""
    for label, rx in PATTERNS:
        if rx.search(text):
            return label
    return None


def redact(text: str) -> str:
    for label, rx in PATTERNS:
        text = rx.sub(f"[REDACTED {label}]", text)
    return text
