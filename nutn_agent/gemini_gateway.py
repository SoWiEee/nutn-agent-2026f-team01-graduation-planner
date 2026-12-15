"""The one seam that decides whether Gemini may run, with which settings and client, and what is audited.

Callers use module attributes (``gemini_gateway.open_client(...)``) so one patch here intercepts every caller.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

from . import safety_audit

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_GEMINI_ENTERPRISE_LOCATION = "global"


class Settings(NamedTuple):
    project: str
    location: str
    model: str


def _load_setting(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value

    dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    if dotenv_path.is_file():
        for raw_line in dotenv_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if line.startswith("export "):
                line = line[len("export ") :].lstrip()
            key, separator, setting = line.partition("=")
            if separator and key.strip() == name:
                setting = setting.strip()
                if len(setting) >= 2 and setting[0] == setting[-1] and setting[0] in "\"'":
                    setting = setting[1:-1]
                if setting:
                    return setting
    return default


def settings() -> Settings:
    """Read on every call so environment and .env changes apply without a restart."""
    return Settings(_load_setting("GOOGLE_CLOUD_PROJECT"),
                    _load_setting("GOOGLE_CLOUD_LOCATION", DEFAULT_GEMINI_ENTERPRISE_LOCATION),
                    _load_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL))


def open_client(project: str, location: str, *, timeout_ms: int = 30000):
    try:
        from google import genai
    except ImportError:
        from .generation import GenerationError  # Lazy: generation imports this module.
        raise GenerationError(
            "尚未安裝 Google Gen AI SDK，請在專案根目錄執行 `uv sync`。"
        ) from None
    from google.genai import types
    return genai.Client(enterprise=True, project=project, location=location,
                        http_options=types.HttpOptions(timeout=timeout_ms,
                            retry_options=types.HttpRetryOptions(attempts=1)))


def gate(enabled: object, surface: str, value: object = "") -> bool:
    """Only a real ``True`` opts in; anything else records one consent block. Never raises."""
    if enabled is True:
        return True
    safety_audit.record(surface, "blocked", "gemini_consent_required", value)  # fail-soft by contract
    return False
