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
DEFAULT_API_KEY_MODEL = "gemini-helium"
THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")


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


def uses_api_key() -> bool:
    """GEMINI_BACKEND=api_key calls the Gemini Developer API; anything else stays on Google Cloud."""
    return _load_setting("GEMINI_BACKEND").lower() == "api_key"


def provider_name() -> str:
    return "Google Gemini API" if uses_api_key() else "Google Gemini Enterprise Agent Platform"


def token_usage(responses: list) -> dict[str, int | None]:
    """Tokens Google reported for these replies, added up; None where no reply reported a count."""
    def total(field: str) -> int | None:
        counts = [getattr(getattr(response, "usage_metadata", None), field, None) for response in responses]
        known = [count for count in counts if type(count) is int]
        return sum(known) if known else None

    return {"input_tokens": total("prompt_token_count"), "cached_input_tokens": total("cached_content_token_count"),
            "output_tokens": total("candidates_token_count"), "thinking_tokens": total("thoughts_token_count"),
            "total_tokens": total("total_token_count")}


def error_text(error: BaseException) -> str:
    """Provider error text for a result or trace. Google may quote the key back, for example in a 403."""
    text, key = str(error), _load_setting("GEMINI_API_KEY")
    return text.replace(key, "[已移除 API key]") if key else text


NO_CREDIT = "Gemini 的預付額度用完了，重試沒有用；請到 Google AI Studio 的帳單頁加值。"


def out_of_credit(error: BaseException) -> bool:
    return getattr(error, "code", None) == 402


def access_denied_message() -> str:
    if uses_api_key():
        return "Google 拒絕這把 API key；請確認 .env 的 GEMINI_API_KEY 有效，且專案可以使用這個模型。"
    return "Google Cloud 拒絕存取；請確認 Vertex AI API 已啟用，且 ADC 帳號有 Vertex AI 使用權限。"


def settings() -> Settings:
    """Read on every call so environment and .env changes apply without a restart."""
    if uses_api_key():
        # Callers treat an empty project as "not configured"; the key itself never leaves this module.
        return Settings("api-key" if _load_setting("GEMINI_API_KEY") else "", "",
                        _load_setting("GEMINI_API_MODEL", DEFAULT_API_KEY_MODEL))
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

    def __init__(self, client, thinking_level: str = ""):
        self._client, self.models, self._thinking_level = client, self, thinking_level

    def generate_content(self, *, contents, config=None, **request):
        if isinstance(config, dict):
            if "system_instruction" in config:
                config = {**config, "system_instruction": _clean(config["system_instruction"])}
        elif config is not None and getattr(config, "system_instruction", None) is not None:
            config = config.model_copy(update={"system_instruction": _clean(config.system_instruction)})
        if self._thinking_level:
            from google.genai import types
            config = types.GenerateContentConfig(**config) if isinstance(config, dict) else (
                config or types.GenerateContentConfig())
            if config.thinking_config is None:
                config = config.model_copy(update={"thinking_config": types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel(self._thinking_level.upper()))})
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
    options = types.HttpOptions(timeout=timeout_ms, retry_options=types.HttpRetryOptions(attempts=1))
    if uses_api_key():
        level = _load_setting("GEMINI_THINKING_LEVEL", "minimal").lower()
        return RedactingClient(genai.Client(enterprise=False, api_key=_load_setting("GEMINI_API_KEY"), http_options=options),
                               level if level in THINKING_LEVELS else "minimal")
    return RedactingClient(genai.Client(enterprise=True, project=project, location=location, http_options=options))


def gate(enabled: object, surface: str, value: object = "") -> bool:
    """Only a real ``True`` opts in; anything else records one consent block. Never raises."""
    if enabled is True:
        return True
    safety_audit.record(surface, "blocked", "gemini_consent_required", value)  # fail-soft by contract
    return False
