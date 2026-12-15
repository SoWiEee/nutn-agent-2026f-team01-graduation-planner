"""Replace personal identifiers in user free text before it can reach Gemini."""

from __future__ import annotations

import re

STUDENT_ID_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]?1[01]\d{6}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE_RE = re.compile(r"(?<![\d+])(?:\+886[-\s]?|0)9\d{2}[-\s]?\d{3}[-\s]?\d{3}(?!\d)")
PLACEHOLDERS = ("[學號]", "[email]", "[手機]", "[密碼]")


def redact(text: str) -> tuple[str, list[str]]:
    """Return redacted text and one placeholder per finding; raw values are never returned."""
    from .gemini_gateway import _load_setting  # Lazy: the gateway imports the audit log, which imports this module.

    findings: list[str] = []
    for name, placeholder in (("STUDENT_PASSWD", "[密碼]"), ("STUDENT_ID", "[學號]")):
        secret = _load_setting(name)
        # shortcut: secrets under 4 characters are skipped to avoid shredding ordinary text.
        if len(secret) >= 4 and secret in text:
            findings += [placeholder] * text.count(secret)
            text = text.replace(secret, placeholder)
    for pattern, placeholder in ((EMAIL_RE, "[email]"), (PHONE_RE, "[手機]"), (STUDENT_ID_RE, "[學號]")):
        text, count = pattern.subn(placeholder, text)
        findings += [placeholder] * count
    return text, findings


def has_placeholder(text: str) -> bool:
    return any(placeholder in text for placeholder in PLACEHOLDERS)
