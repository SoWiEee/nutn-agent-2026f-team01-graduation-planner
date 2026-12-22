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


def _clean(value):
    """The same request value with personal identifiers replaced, whatever SDK shape carries it."""
    from pydantic import BaseModel

    if isinstance(value, str):
        return safety_audit.redacted("gateway", value)
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_clean(item) for item in value)
    if isinstance(value, BaseModel):
        return value.model_copy(update={name: _clean(getattr(value, name)) for name in value.model_fields_set})
    return value


class RedactingClient:
    """Last stop before the network: a call site that forgot to redact still sends no identifier."""

    def __init__(self, client):
        self._client, self.models = client, self

    def generate_content(self, *, contents, config=None, **request):
        if isinstance(config, dict):
            if "system_instruction" in config:
                config = {**config, "system_instruction": _clean(config["system_instruction"])}
        elif getattr(config, "system_instruction", None) is not None:
            config = config.model_copy(update={"system_instruction": _clean(config.system_instruction)})
        return self._client.models.generate_content(contents=_clean(contents), config=config, **request)

    def close(self):
        self._client.close()


def open_client(project: str, location: str, *, timeout_ms: int = 30000):
    try:
        from google import genai
    except ImportError:
        from .generation import GenerationError  # Lazy: generation imports this module.
        raise GenerationError(
            "尚未安裝 Google Gen AI SDK，請在專案根目錄執行 `uv sync`。"
        ) from None
    from google.genai import types
    return RedactingClient(genai.Client(
        enterprise=True, project=project, location=location,
        http_options=types.HttpOptions(timeout=timeout_ms, retry_options=types.HttpRetryOptions(attempts=1))))


def gate(enabled: object, surface: str, value: object = "") -> bool:
    """Only a real ``True`` opts in; anything else records one consent block. Never raises."""
    if enabled is True:
        return True
    safety_audit.record(surface, "blocked", "gemini_consent_required", value)  # fail-soft by contract
    return False
