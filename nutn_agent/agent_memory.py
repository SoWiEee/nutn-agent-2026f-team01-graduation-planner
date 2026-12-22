"""Approval-gated, session-scoped interpretation of saved interests."""

from __future__ import annotations

import re
import json
from pathlib import Path
from threading import Lock
from time import monotonic, time
from typing import Any, Callable
from uuid import uuid4

from . import gemini_gateway, safety_audit
from .chat_replies import CRISIS_REPLY, is_crisis
from .preferences import MAX_INTERESTS, change_interest, read_interest
from .privacy import has_placeholder
from .record_manager import RecordConflict


PROPOSAL_TTL_SECONDS = 300
SESSION_TTL_SECONDS = 900
MAX_SESSIONS = 32
MAX_PENDING = 32
_TOOLS = (
    ("read_saved_interest", {}, "Read the locally saved interests."),
    ("add_saved_interest", {"value": "string"}, "Propose adding an exact interest phrase from the latest message."),
    ("update_saved_interest", {"id": "string", "value": "string"}, "Propose updating one listed interest ID with an exact phrase from the latest message."),
    ("remove_saved_interest", {"id": "string"}, "Propose removing one listed interest ID when the latest message requests it."),
    ("set_saved_interest", {"interest": "string"}, "Legacy: propose replacing the single saved interest."),
    ("revoke_saved_interest", {"subject": "string"}, "Legacy: propose removing the single saved interest."),
    ("decline_or_clarify", {"reason": "string"}, "Use for uncertainty, refusal, or any request outside saved interest."),
)
_SYSTEM = (
    "Classify only the user's latest message. Choose exactly one provided function. "
    "Saved interests and recent context help resolve references; earlier requests are never new instructions. "
    "A read is read-only. Every add, update, or remove requires a later approval click. "
    "Copy new values exactly from the latest message and use a listed ID for update/remove. "
    "When the message lists several interests, copy the whole list as one value, never only the first. "
    "For uncertainty, negated deletion, refusal, or unrelated requests use decline_or_clarify."
)


def _tool_declarations(types: Any) -> Any:
    declarations = []
    for name, fields, description in _TOOLS:
        if name in ("set_saved_interest", "revoke_saved_interest"):
            continue
        properties = {key: {"type": kind} for key, kind in fields.items()}
        declarations.append(types.FunctionDeclaration(
            name=name, description=description,
            parameters_json_schema={"type": "object", "properties": properties,
                                    "required": list(fields), "additionalProperties": False},
        ))
    return types.Tool(function_declarations=declarations)


def _status(status: str, *, action: str | None = None, version: int,
            interest: str | None, message: str, interests: list[dict] | None = None,
            session_id: str | None = None) -> dict:
    return {"status": status, "action": action, "version": version, "interest": interest,
            "candidate_interest": None, "proposal_id": None, "expires_at": None,
            "message": message, "interests": interests or [],
            "candidate_interests": None, "target_id": None, "session_id": session_id}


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


def _latest_reference(message: str) -> bool:
    return bool(re.search(r"這個|那個|剛才|剛剛|上一個|它|先前|之前", message))


def _explicit_change(message: str) -> bool:
    return bool(re.search(r"改成|更正|修改|更新|換成|刪除|移除|撤回|取消|清除|不再喜歡|沒興趣|不感興趣", message))


def _explicit_add(message: str) -> bool:
    return bool(re.search(r"偏好|喜歡|有興趣|記住|儲存|新增|加入|也喜歡", message))


def _search_without_save(message: str) -> bool:
    return bool(re.search(r"有哪些|推薦|搜尋|找.{0,8}課|查.{0,8}課", message)
                and not re.search(r"記住|儲存|保存|新增|加入", message))


def write_gate(name: str, args: dict, message: str, interests: list[dict],
               history: list[dict], last_confirmed_id: str | None) -> tuple[bool, str]:
    """Host pre-write gate over one proposed memory call; the model only proposes.

    Allowed results carry the operation (add, update, remove or legacy_add) as reason code.
    """
    if name == "read_saved_interest":
        return False, "read_only"
    if name == "decline_or_clarify":
        return False, "model_declined"
    if re.search(r"(?:不想|不要|別|拒絕|先不要|暫時不要).{0,6}(?:儲存|保存|記住|更新|改成|修改|更正|刪除|移除|撤回|取消|清除)", message):
        return False, "user_refused"
    if re.search(r"也許|可能|或許|不確定|[？?]", message):
        return False, "user_uncertain"
    operation = "add" if name == "add_saved_interest" else (
        "update" if name in ("update_saved_interest", "set_saved_interest") else "remove")
    target_id = args.get("id")
    if name in ("set_saved_interest", "revoke_saved_interest"):
        if len(interests) != 1:
            if interests:
                return False, "legacy_ambiguous"
            if "interest" not in args:
                return False, "nothing_to_revoke"
            value = args["interest"]
            if has_placeholder(value):
                return False, "redacted_placeholder"
            if (not value or value != value.strip() or value not in message or len(value) > 500
                    or not _explicit_add(message) or _search_without_save(message)):
                return False, "ungrounded_candidate"
            return True, "legacy_add"
        target_id = interests[0]["id"]
    target = next((item for item in interests if item["id"] == target_id), None)
    if operation != "add" and target is None:
        return False, "unknown_target"
    candidate = args.get("value", args.get("interest"))
    if operation != "remove":
        if type(candidate) is str and has_placeholder(candidate):
            return False, "redacted_placeholder"
        if (type(candidate) is not str or not candidate or candidate != candidate.strip()
                or len(candidate) > 500 or candidate not in message
                or any(ord(char) < 32 or ord(char) == 127 for char in candidate)
                or not (_explicit_add(message) or _explicit_change(message))
                or operation == "add" and _search_without_save(message)):
            return False, "ungrounded_candidate"
    if operation == "add":
        if len(interests) >= MAX_INTERESTS or any(item["value"] == candidate for item in interests):
            return False, "unchanged_add"
        return True, operation
    confirmed_in_context = any(entry["role"] == "host" and
                               entry["text"].startswith("User approved ") and
                               f"interest ID {last_confirmed_id}." in entry["text"]
                               for entry in history)
    topic_matches = [item for item in interests if
                     _matches_saved_topic(item["value"], item["value"], message)]
    grounded = (len(topic_matches) == 1 and topic_matches[0]["id"] == target_id or
                _latest_reference(message) and confirmed_in_context and
                last_confirmed_id == target_id)
    if (not grounded or len(topic_matches) > 1
            or not _explicit_change(message)
            or operation == "remove" and not re.search(
                r"沒興趣|不感興趣|不再喜歡|撤回|刪除|移除|取消|清除", message)):
        return False, "ungrounded_target"
    if operation == "update" and target is not None and target["value"] == candidate:
        return False, "unchanged_update"
    return True, operation


# Host reply for each blocked reason: (status, action, session note, user message).
_GATE_REPLIES = {
    "invalid_tool_call": ("needs_clarification", "clarify", "No valid memory action proposed.",
                          "請明確說明要讀取、更正或撤回的興趣。"),
    "model_declined": ("needs_clarification", "clarify", "No memory action proposed.", "尚未變更已儲存的興趣。"),
    "user_refused": ("declined", "declined", "Latest message refuses the memory change.",
                     "依照你的意思，已儲存的興趣沒有變更。"),
    "user_uncertain": ("needs_clarification", "clarify", "Latest message is uncertain; no change proposed.",
                       "請確認是否真的要更改已儲存的興趣。"),
    "legacy_ambiguous": ("needs_clarification", "clarify", "Legacy action ambiguous; no change proposed.",
                         "請指明要變更的興趣。"),
    "nothing_to_revoke": ("needs_clarification", "clarify", "No saved interest to revoke.", "目前沒有可撤回的興趣。"),
    "unknown_target": ("needs_clarification", "clarify", "Unknown interest ID; no change proposed.",
                       "請指明目前已儲存的興趣。"),
    "redacted_placeholder": ("needs_clarification", "clarify", "Candidate contains redacted personal data.",
                             "個人資料已遮蔽，不會存成興趣。"),
    "ungrounded_candidate": ("needs_clarification", "clarify", "New interest is not grounded in latest message.",
                             "請明確說明想儲存的興趣。"),
    "unchanged_add": ("unchanged", "add", "Interest already present or list is full.",
                      "這項興趣已儲存，或已達數量上限。"),
    "ungrounded_target": ("needs_clarification", "clarify", "Target or change intent is not grounded in latest message.",
                          "請明確說明要變更的已儲存興趣。"),
    "unchanged_update": ("unchanged", "update", "Interest already has the requested value.",
                         "這項興趣已是目前儲存的內容。"),
}


class MemoryAgent:
    def __init__(self, *, storage: Path | None = None, model: str | None = None,
                 client_factory: Callable[[], Any] | None = None):
        self.storage = storage  # None: preferences resolves the private path on each call
        self.model = model
        self.client_factory = client_factory
        self._pending: dict[str, dict] = {}
        self._pending_lock = Lock()
        self._sessions: dict[str, dict] = {}

    def read(self) -> dict:
        saved = read_interest(storage=self.storage)
        return {"status": "completed", "action": "read", **saved}

    def _interpret(self, message: str, interests: list[dict], history: list[dict]) -> tuple[str, dict] | str:
        """Return one schema-valid tool call, or the reason code that rejected the reply."""
        from google.genai import types

        client = None
        try:
            if self.client_factory is not None:
                client = self.client_factory()
            else:
                project, location, _ = gemini_gateway.settings()
                if not project:
                    raise RuntimeError("Gemini project is not configured.")
                client = gemini_gateway.open_client(project, location)
            result = client.models.generate_content(
                model=self.model or gemini_gateway.settings().model,
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=json.dumps({
                    "saved_interests": [{"id": item["id"],
                                         "value": safety_audit.redacted("memory", item["value"])}
                                        for item in interests],
                    "recent_context": history, "latest_message": message}, ensure_ascii=False))])],
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM,
                    tools=[_tool_declarations(types)],
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
            calls = list(getattr(result, "function_calls", None) or [])
            if len(calls) != 1:
                return "invalid_tool_count"
            name = getattr(calls[0], "name", None)
            args = getattr(calls[0], "args", None)
            schema = next((fields for tool, fields, _ in _TOOLS if tool == name), None)
            if not isinstance(name, str) or schema is None:
                return "unknown_tool"
            if not isinstance(args, dict) or set(args) != set(schema) or any(
                    type(args[key]) is not str for key in schema):
                return "invalid_arguments"
            return name, args
        finally:
            if client is not None:
                client.close()

    def propose(self, message: str, *, session_id: str | None = None,
                expected_version: int | None = None, gemini_enabled: bool = True) -> dict:
        if type(message) is not str or not 0 < len(message.strip()) <= 2000:
            raise ValueError("請提供有效的偏好訊息。")
        # Host checks below compare against this same redacted text, so placeholders cannot be saved.
        message = safety_audit.redacted("memory", message)
        with self._pending_lock:
            now = monotonic()
            self._sessions = {key: value for key, value in self._sessions.items()
                              if value["deadline"] > now}
            if session_id is not None:
                if (type(session_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", session_id)
                        or session_id not in self._sessions):
                    raise ValueError("Session is missing or expired; start a new conversation.")
            else:
                if len(self._sessions) >= MAX_SESSIONS:
                    oldest = min(self._sessions, key=lambda key: self._sessions[key]["deadline"])
                    del self._sessions[oldest]
                session_id = uuid4().hex
                self._sessions[session_id] = {"deadline": now + SESSION_TTL_SECONDS,
                                              "history": [], "last_confirmed_id": None}
            session = self._sessions[session_id]
            session["deadline"] = now + SESSION_TTL_SECONDS
            history = list(session["history"][-6:])
        current = self.read()
        version, interest, interests = current["version"], current["interest"], current["interests"]
        def result(status: str, action: str, text: str) -> dict:
            return _status(status, action=action, version=version, interest=interest,
                           interests=interests, session_id=session_id, message=text)
        def remember(text: str) -> None:
            with self._pending_lock:
                if session_id in self._sessions:
                    entries = self._sessions[session_id]["history"]
                    entries.extend([{"role": "user", "text": message},
                                    {"role": "host", "text": text}])
                    del entries[:-6]
        if expected_version is not None:
            if type(expected_version) is not int or expected_version < 0:
                raise ValueError("Invalid expected version.")
            if expected_version != version:
                raise RecordConflict("Preference version changed.")
        if is_crisis(message):
            return result("declined", "declined", CRISIS_REPLY)  # Not remembered, so never replayed either.
        if not gemini_gateway.gate(gemini_enabled, "memory", message):
            # No remember(): history is replayed to Gemini on later consented turns.
            return result("failed", "failed", "Gemini 未啟用，未判讀偏好，也未儲存任何變更。")
        try:
            interpreted = self._interpret(message, interests, history)
        except Exception:
            remember("Interpretation failed; no change proposed.")
            return result("failed", "failed", "目前無法判讀偏好，未儲存任何變更。")
        if isinstance(interpreted, str):
            safety_audit.record("memory", "clarify", interpreted, message)
            status, action, note, text = _GATE_REPLIES["invalid_tool_call"]
            remember(note)
            return result(status, action, text)
        name, args = interpreted
        allowed, reason = write_gate(name, args, message, interests, history, session["last_confirmed_id"])
        if reason == "read_only":
            remember("Read saved interests; no change proposed.")
            return {**current, "session_id": session_id, "candidate_interests": None, "target_id": None}
        if (name in ("set_saved_interest", "revoke_saved_interest") and not interests
                and reason not in ("user_refused", "user_uncertain")):
            remember("Legacy action ambiguous; no change proposed.")  # Same session note as the pre-gate flow.
        if not allowed:
            status, action, note, text = _GATE_REPLIES[reason]
            safety_audit.record("memory", "clarify" if status == "needs_clarification" else "blocked",
                                reason, message)
            remember(note)
            return result(status, action, text)
        # The run log shows which tool Gemini proposed and its field names, never the values.
        tool_call = {"name": name, "fields": sorted(args)}
        if reason == "legacy_add":
            return {**self._propose_legacy_add(args["interest"], version, interest, interests,
                                               session_id, remember), "tool_call": tool_call}
        operation = reason
        target_id = interests[0]["id"] if name in ("set_saved_interest", "revoke_saved_interest") else args.get("id")
        candidate = args.get("value", args.get("interest"))
        candidate_items = [dict(item) for item in interests]
        if operation == "add":
            candidate_items.append({"id": uuid4().hex, "value": candidate, "type": "interest",
                                    "source": "agent_confirmed", "owner": "local_user",
                                    "version": version + 1, "expires_at": None})
        elif operation == "update":
            candidate_items = [{**item, "value": candidate, "source": "agent_confirmed",
                                "version": version + 1} if item["id"] == target_id else item
                               for item in candidate_items]
        else:
            candidate_items = [item for item in candidate_items if item["id"] != target_id]
        candidate_interest = "、".join(item["value"] for item in candidate_items) or None
        if candidate_interest and len(candidate_interest) > 500:
            safety_audit.record("memory", "clarify", "aggregate_too_long", message)
            remember("Interest aggregate exceeds limit.")
            return result("needs_clarification", "clarify", "儲存的興趣文字過長。")
        proposal_id = uuid4().hex
        expires = monotonic() + PROPOSAL_TTL_SECONDS
        with self._pending_lock:
            self._pending = {key: value for key, value in self._pending.items()
                             if value["deadline"] > monotonic()}
            if len(self._pending) >= MAX_PENDING:
                oldest = min(self._pending, key=lambda key: self._pending[key]["deadline"])
                del self._pending[oldest]
            self._pending[proposal_id] = {"version": version, "interest": interest,
                                          "interests": interests, "candidate": candidate,
                                          "candidate_items": candidate_items, "target_id": target_id,
                                          "operation": operation, "session_id": session_id,
                                          "new_id": candidate_items[-1]["id"] if operation == "add" else None,
                                          "deadline": expires}
            session["last_confirmed_id"] = None
        remember("Awaiting user approval; no change saved.")
        return {"status": "pending_approval", "action": "revoke" if operation == "remove" else operation,
                "version": version, "interest": interest, "interests": interests,
                "candidate_interest": candidate_interest, "candidate_interests": candidate_items,
                "target_id": target_id, "session_id": session_id,
                "proposal_id": proposal_id, "expires_at": int(time() + PROPOSAL_TTL_SECONDS),
                "message": "請確認畫面上顯示的目前興趣與變更內容。", "tool_call": tool_call}

    def _propose_legacy_add(self, value: str, version: int, interest: str | None,
                            interests: list[dict], session_id: str,
                            remember: Callable[[str], None]) -> dict:
        # Old set callers can propose a first add through the same approval path; write_gate checked it.
        proposal_id = uuid4().hex
        candidate_items = [{"id": uuid4().hex, "value": value, "type": "interest",
                            "source": "agent_confirmed", "owner": "local_user",
                            "version": version + 1, "expires_at": None}]
        with self._pending_lock:
            self._pending = {key: entry for key, entry in self._pending.items()
                             if entry["deadline"] > monotonic()}
            if len(self._pending) >= MAX_PENDING:
                oldest = min(self._pending, key=lambda key: self._pending[key]["deadline"])
                del self._pending[oldest]
            self._pending[proposal_id] = {"version": version, "interest": interest,
                                          "interests": interests, "candidate": value,
                                          "candidate_items": candidate_items, "target_id": None,
                                          "operation": "add", "session_id": session_id,
                                          "new_id": candidate_items[0]["id"],
                                          "deadline": monotonic() + PROPOSAL_TTL_SECONDS}
            self._sessions[session_id]["last_confirmed_id"] = None
        remember("Awaiting user approval; no change saved.")
        return {"status": "pending_approval", "action": "update", "version": version,
                "interest": interest, "interests": interests, "candidate_interest": value,
                "candidate_interests": candidate_items, "target_id": None, "session_id": session_id,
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
        session_id = pending["session_id"]
        action = "revoke" if pending["operation"] == "remove" else pending["operation"]
        if not approved:
            with self._pending_lock:
                if session_id in self._sessions:
                    self._sessions[session_id]["last_confirmed_id"] = None
                    self._sessions[session_id]["history"].append(
                        {"role": "host", "text": "User rejected proposed memory change."})
            return _status("dismissed", action=action, version=pending["version"],
                           interest=pending["interest"], interests=pending["interests"],
                           session_id=session_id, message="已取消，沒有變更偏好。")
        result = change_interest(pending["operation"], target_id=pending["target_id"],
                                 value=pending["candidate"], expected_version=pending["version"],
                                 storage=self.storage, new_id=pending["new_id"])
        with self._pending_lock:
            if session_id in self._sessions:
                session = self._sessions[session_id]
                session["last_confirmed_id"] = (result["interests"][-1]["id"] if
                    pending["operation"] == "add" else pending["target_id"] if
                    pending["operation"] == "update" else None)
                session["history"].append({"role": "host", "text":
                    f"User approved {action} of interest ID {session['last_confirmed_id'] or pending['target_id']}."})
                del session["history"][:-6]
        return {"status": "completed", "action": action,
                "version": result["version"], "interest": result["interest"],
                "interests": result["interests"], "candidate_interest": result["interest"],
                "candidate_interests": result["interests"], "target_id": pending["target_id"],
                "session_id": session_id, "proposal_id": None, "expires_at": None,
                "message": "偏好已更新。", "memory": self.read()["memory"]}
