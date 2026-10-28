"""One-turn Gemini interpretation of a local, approval-gated interest memory."""

from __future__ import annotations

import re
from pathlib import Path
from threading import Lock
from time import monotonic, time
from typing import Any, Callable
from uuid import uuid4

from .generation import (DEFAULT_GEMINI_ENTERPRISE_LOCATION, DEFAULT_GEMINI_MODEL,
                         _create_agent_platform_client, _load_setting)
from .preferences import PRIVATE_FILE, read_interest, update_interest
from .record_manager import RecordConflict


PROPOSAL_TTL_SECONDS = 300
_TOOLS = (
    ("read_saved_interest", {}, "Read the locally saved interest; never infer an unsaved interest."),
    ("set_saved_interest", {"interest": "string"}, "Propose replacing the saved interest with the exact interest phrase stated by the user."),
    ("revoke_saved_interest", {"subject": "string"}, "Propose removing the saved interest when the user clearly withdraws its specific topic; copy the topic from the latest message."),
    ("decline_or_clarify", {"reason": "string"}, "Use for uncertainty, refusal, or any request outside saved interest."),
)
_SYSTEM = (
    "Classify the user's latest message. Choose exactly one provided function. "
    "A read is read-only. A set or revoke is merely a proposal requiring a later user approval click; "
    "never treat your output as approval. Copy the interest or revoked subject exactly from the user text. "
    "For uncertainty, negated deletion, refusal, or unrelated requests use decline_or_clarify. "
    "No saved preference value is supplied to you."
)


def _tool_declarations(types: Any) -> Any:
    declarations = []
    for name, fields, description in _TOOLS:
        properties = {key: {"type": kind} for key, kind in fields.items()}
        declarations.append(types.FunctionDeclaration(
            name=name, description=description,
            parameters_json_schema={"type": "object", "properties": properties,
                                    "required": list(fields), "additionalProperties": False},
        ))
    return types.Tool(function_declarations=declarations)


def _status(status: str, *, action: str | None = None, version: int,
            interest: str | None, message: str) -> dict:
    return {"status": status, "action": action, "version": version, "interest": interest,
            "candidate_interest": None, "proposal_id": None, "expires_at": None,
            "message": message}


def _normalized(value: str) -> str:
    return re.sub(r"\s+", "", value).casefold()


def _specific_topic(value: str) -> str:
    topic = _normalized(value)
    for generic in ("我喜歡", "我現在", "沒興趣", "不感興趣", "不再喜歡", "相關", "課程",
                    "東西", "興趣", "偏好", "主題", "領域", "學習", "關於", "這個", "那個", "以前", "現在", "的"):
        topic = topic.replace(generic, "")
    return topic


def _matches_saved_topic(subject: str, saved: str, message: str) -> bool:
    stated, existing, utterance = map(_specific_topic, (subject, saved, message))
    if stated == existing and len(stated) >= 2 and stated in utterance:
        return True
    # A paraphrase must still share a concrete four-character topic in all three texts.
    return any(stated[index:index + 4] in existing and stated[index:index + 4] in utterance
               for index in range(max(0, len(stated) - 3)))


class MemoryAgent:
    def __init__(self, *, storage: Path = PRIVATE_FILE, model: str | None = None,
                 client_factory: Callable[[], Any] | None = None):
        self.storage = storage
        self.model = model
        self.client_factory = client_factory
        self._pending: dict[str, dict] = {}
        self._pending_lock = Lock()

    def read(self) -> dict:
        saved = read_interest(storage=self.storage)
        return {"status": "completed", "action": "read", **saved}

    def _interpret(self, message: str) -> tuple[str, dict] | None:
        from google.genai import types

        client = None
        try:
            if self.client_factory is not None:
                client = self.client_factory()
            else:
                project = _load_setting("GOOGLE_CLOUD_PROJECT")
                if not project:
                    raise RuntimeError("Gemini project is not configured.")
                client = _create_agent_platform_client(
                    project, _load_setting("GOOGLE_CLOUD_LOCATION", DEFAULT_GEMINI_ENTERPRISE_LOCATION))
            result = client.models.generate_content(
                model=self.model or _load_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=message)])],
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM,
                    tools=[_tool_declarations(types)],
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
            calls = list(getattr(result, "function_calls", None) or [])
            if len(calls) != 1:
                return None
            name = getattr(calls[0], "name", None)
            args = getattr(calls[0], "args", None)
            schema = next((fields for tool, fields, _ in _TOOLS if tool == name), None)
            if schema is None or not isinstance(args, dict) or set(args) != set(schema):
                return None
            if any(type(args[key]) is not str for key in schema):
                return None
            return name, args
        finally:
            if client is not None:
                client.close()

    def propose(self, message: str, *, expected_version: int | None = None) -> dict:
        if type(message) is not str or not 0 < len(message.strip()) <= 2000:
            raise ValueError("請提供有效的偏好訊息。")
        current = self.read()
        version, interest = current["version"], current["interest"]
        if expected_version is not None:
            if type(expected_version) is not int or expected_version < 0:
                raise ValueError("Invalid expected version.")
            if expected_version != version:
                raise RecordConflict("Preference version changed.")
        try:
            interpreted = self._interpret(message)
        except Exception:
            return _status("failed", action="failed", version=version, interest=interest,
                           message="目前無法判讀偏好，未儲存任何變更。")
        if interpreted is None:
            return _status("needs_clarification", action="clarify", version=version, interest=interest,
                           message="請明確說明要讀取、更正或撤回的興趣。")
        name, args = interpreted
        if name == "read_saved_interest":
            return current
        if name == "decline_or_clarify":
            return _status("needs_clarification", action="clarify", version=version, interest=interest,
                           message="尚未變更已儲存的興趣。")
        if re.search(r"(?:不想|不要|別|拒絕|先不要|暫時不要).{0,6}(?:儲存|保存|記住|更新|改成|修改|更正|刪除|移除|撤回|取消|清除)", message):
            return _status("declined", action="declined", version=version, interest=interest,
                           message="依照你的意思，已儲存的興趣沒有變更。")
        if re.search(r"也許|可能|或許|不確定|[？?]", message):
            return _status("needs_clarification", action="clarify", version=version, interest=interest,
                           message="請確認是否真的要更改已儲存的興趣。")
        if name == "set_saved_interest":
            candidate = args["interest"].strip()
            if (not candidate or len(candidate) > 500 or _normalized(candidate) not in _normalized(message)
                    or not re.search(r"偏好|喜歡|有興趣|想學|改成|更正|記住|儲存", message)):
                return _status("needs_clarification", action="clarify", version=version, interest=interest,
                               message="請明確說明想儲存的興趣。")
            action = "update"
        else:
            subject = args["subject"].strip()
            if (not interest or not subject or len(subject) > 500
                    or not _matches_saved_topic(subject, interest, message)
                    or not re.search(r"沒興趣|不感興趣|不再喜歡|撤回|刪除|移除|取消", message)):
                return _status("needs_clarification", action="clarify", version=version, interest=interest,
                               message="請明確說明要撤回的已儲存興趣。")
            candidate = None
            action = "revoke"
        if interest == candidate:
            return _status("unchanged", action=action, version=version, interest=interest,
                           message="這項興趣已是目前儲存的內容。")
        proposal_id = uuid4().hex
        expires = monotonic() + PROPOSAL_TTL_SECONDS
        with self._pending_lock:
            self._pending = {key: value for key, value in self._pending.items()
                             if value["deadline"] > monotonic()}
            self._pending[proposal_id] = {"version": version, "interest": interest,
                                          "candidate": candidate, "action": action,
                                          "deadline": expires}
        return {"status": "pending_approval", "action": action, "version": version,
                "interest": interest, "candidate_interest": candidate,
                "proposal_id": proposal_id, "expires_at": int(time() + PROPOSAL_TTL_SECONDS),
                "message": "請確認畫面上顯示的目前興趣與變更內容。"}

    def decide(self, proposal_id: str, *, approved: bool) -> dict:
        if type(proposal_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", proposal_id):
            raise ValueError("Invalid proposal ID.")
        if type(approved) is not bool:
            raise ValueError("Approval must be boolean.")
        with self._pending_lock:
            pending = self._pending.pop(proposal_id, None)
        if pending is None or pending["deadline"] <= monotonic():
            raise ValueError("Proposal is missing or expired.")
        if not approved:
            return _status("dismissed", action=pending["action"], version=pending["version"],
                           interest=pending["interest"], message="已取消，沒有變更偏好。")
        result = update_interest(pending["candidate"], expected_version=pending["version"],
                                 storage=self.storage)
        return {"status": "completed", "action": pending["action"],
                "version": result["version"], "interest": result["interest"],
                "candidate_interest": result["interest"], "proposal_id": None,
                "expires_at": None, "message": "偏好已更新。", "memory": self.read()["memory"]}
