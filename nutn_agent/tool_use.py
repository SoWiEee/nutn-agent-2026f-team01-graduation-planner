"""Small, explicit tool host for the Week 5 Tool-Use/MCP slice."""

from __future__ import annotations

import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .private_storage import MAX_STORED_BYTES, atomic_json, locked, private_path, read_json
from . import safety_audit


REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,99}$")
_ROOT = Path(__file__).resolve().parents[1]


def draft_path() -> Path:
    """Drafts predate the private folder, so they keep their old place unless the private data is redirected."""
    if os.environ.get("NUTN_PRIVATE_DIR"):
        return private_path("plan_drafts.json")
    return _ROOT / ".local" / "plan_drafts.json"


COURSE_IDS = tuple(
    source["course_id"]
    for source in json.loads((Path(__file__).resolve().parents[1] / "data/source_registry.json").read_text(encoding="utf-8"))["sources"]
)

def _past_ids() -> tuple[str, ...]:
    from .past_corpus import past_sources
    return tuple(card["course_id"] for card in past_sources()[0])


# Reading also covers courses with no syllabus this term, answered from their latest earlier syllabus.
READ_COURSE_IDS = COURSE_IDS + _past_ids()


class ToolError(RuntimeError):
    """A host-level tool error with an explicit stop reason."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        result_unknown: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.result_unknown = result_unknown
        self.details = details or {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": str(self),
            "retryable": self.retryable,
            "result_unknown": self.result_unknown,
            "details": self.details,
        }


READ_COURSE_TOOL = {
    "name": "read_course_data",
    "description": (
        "Read one indexed NUTN Computer Science course: title, credits, category, term, the "
        "syllabus text as chunks with chunk_id and locator, and the source URL. A course with no "
        "syllabus this term comes from its latest earlier syllabus, so check term before calling "
        "it current. Read-only; never reports current enrollment or future offerings."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "course_id": {
                "type": "string",
                "enum": list(READ_COURSE_IDS),
                "description": "The indexed course identifier.",
            }
        },
        "required": ["course_id"],
        "additionalProperties": False,
    },
    "x-read-only": True,
    "x-confirmation": "not_required",
}

SAVE_PLAN_TOOL = {
    "name": "save_plan_draft",
    "description": (
        "Persist a student planning draft only after the user has explicitly "
        "confirmed this exact write. This is not course registration. Without a confirmation "
        "that matches these arguments, nothing is saved and the host returns "
        "CONFIRMATION_REQUIRED. Repeating a request_id with the same arguments returns the saved "
        "draft; with different arguments it is rejected."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "request_id": {
                "type": "string",
                "description": "Stable idempotency key for this write attempt.",
            },
            "course_id": {
                "type": "string",
                "enum": list(COURSE_IDS),
                "description": "A course with a syllabus this term.",
            },
            "semester": {
                "type": "string",
                "description": "Planning semester as year-term, for example 116-1; the term is 1 or 2.",
            },
            "plan_note": {
                "type": "string",
                "description": "Planning note of up to 1000 characters; send an empty string if there is none. Not an enrollment command.",
            },
        },
        "required": ["request_id", "course_id", "semester", "plan_note"],
        "additionalProperties": False,
    },
    "x-read-only": False,
    "x-confirmation": "required_per_write",
}

GET_PLAN_STATUS_TOOL = {
    "name": "get_plan_draft_status",
    "description": (
        "Read the result of a previously submitted planning-draft request: the saved draft, or "
        "status not_found when nothing was saved under that request_id. Use it to check an "
        "unknown save result before retrying. Read-only."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "request_id": {
                "type": "string",
                "description": "The stable request ID used for the write.",
            }
        },
        "required": ["request_id"],
        "additionalProperties": False,
    },
    "x-read-only": True,
    "x-confirmation": "not_required",
}

TOOL_DEFINITIONS = (READ_COURSE_TOOL, SAVE_PLAN_TOOL, GET_PLAN_STATUS_TOOL)
READ_ONLY_TOOL_NAMES = tuple(
    tool["name"] for tool in TOOL_DEFINITIONS if tool["x-read-only"]
)


def _json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, sort_keys=True))


def arguments_digest(arguments: dict[str, Any]) -> str:
    """Bind a confirmation to the exact write arguments the user was shown."""
    canonical = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _require_object(arguments: Any) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise ToolError("INVALID_ARGUMENTS", "tool arguments must be a JSON object")
    return arguments


def _validate_keys(arguments: dict[str, Any], required: tuple[str, ...]) -> None:
    missing = [key for key in required if key not in arguments]
    if missing:
        raise ToolError(
            "INVALID_ARGUMENTS",
            f"missing required argument: {missing[0]}",
            details={"field": missing[0]},
        )


def _validate_request_id(value: Any) -> str:
    if not isinstance(value, str) or not REQUEST_ID_RE.fullmatch(value):
        raise ToolError(
            "INVALID_ARGUMENTS",
            "request_id must be 1-100 ASCII characters from A-Z, a-z, 0-9, ., _, :, or -",
            details={"field": "request_id"},
        )
    return value


class ToolHost:
    """The trust boundary between a model/tool protocol and local side effects."""

    def __init__(
        self,
        corpus: dict[str, Any],
        registry: dict[str, Any],
        *,
        store_path: Path | str | None = None,
    ) -> None:
        self.corpus = corpus
        self.registry = registry
        self.store_path = draft_path() if store_path is None else Path(store_path)

    def list_tools(self, names: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        allowed = set(names) if names is not None else None
        return [
            _json_copy(tool)
            for tool in TOOL_DEFINITIONS
            if allowed is None or tool["name"] in allowed
        ]

    def call(
        self,
        name: str,
        arguments: Any,
        *,
        confirmed: bool = False,
        confirmation_digest: str | None = None,
    ) -> dict[str, Any]:
        try:
            if name == "read_course_data":
                return self._read_course_data(arguments)
            if name == "get_plan_draft_status":
                return self._get_plan_draft_status(arguments)
            if name == "save_plan_draft":
                return self._save_plan_draft(arguments, confirmed=confirmed,
                                             confirmation_digest=confirmation_digest)
            raise ToolError("UNKNOWN_TOOL", f"tool is not enabled for this host: {name}")
        except ToolError as exc:
            safety_audit.record("tool_host", "clarify" if exc.code == "CONFIRMATION_REQUIRED" else "blocked",
                                exc.code, {"tool": name, "arguments": arguments})
            raise

    @contextmanager
    def _locked_store(self):
        try:
            with locked(self.store_path):
                yield
        except OSError as exc:
            raise ToolError(
                "WRITE_STORE_UNAVAILABLE",
                "could not access local plan-draft state",
                result_unknown=True,
            ) from exc

    def _read_course_data(self, raw_arguments: Any) -> dict[str, Any]:
        arguments = _require_object(raw_arguments)
        _validate_keys(arguments, ("course_id",))
        if set(arguments) != {"course_id"}:
            raise ToolError("INVALID_ARGUMENTS", "read_course_data accepts only course_id")
        course_id = arguments["course_id"]
        if course_id not in READ_COURSE_IDS:
            raise ToolError("INVALID_ARGUMENTS", "unknown course_id", details={"field": "course_id"})

        source = next((item for item in self.registry.get("sources", []) if item.get("course_id") == course_id), None)
        if not source or source.get("status") != "active_for_fixture":
            raise ToolError(
                "READ_SOURCE_UNAVAILABLE",
                "the indexed course source is not active",
                retryable=True,
            )
        chunks = [
            {
                "chunk_id": chunk["chunk_id"],
                "locator": chunk["locator"],
                "text": chunk["text"],
                "supported_aspects": list(chunk.get("supported_aspects", [])),
            }
            for chunk in self.corpus.get("chunks", [])
            if chunk.get("source_id") == source["source_id"]
        ]
        return {
            "tool": "read_course_data",
            "read_only": True,
            "course": {
                "course_id": course_id,
                "title": source["course_title"],
                "title_en": source.get("course_title_en", ""),
                "credits": source["credits"],
                "category": source["category"],
                "term": source["term"],
                "index_version": source.get("index_version") or self.corpus.get("index_version"),
                "chunks": chunks,
            },
            "source": {
                "source_id": source["source_id"],
                "title": source["title"],
                "url": source["original_url"],
                "source_version": source["term"],
                "status": source["status"],
            },
        }

    def _save_plan_draft(self, raw_arguments: Any, *, confirmed: bool,
                         confirmation_digest: str | None = None) -> dict[str, Any]:
        arguments = _require_object(raw_arguments)
        _validate_keys(arguments, ("request_id", "course_id", "semester", "plan_note"))
        if set(arguments) != {"request_id", "course_id", "semester", "plan_note"}:
            raise ToolError("INVALID_ARGUMENTS", "save_plan_draft received an unsupported field")
        request_id = _validate_request_id(arguments["request_id"])
        if arguments["course_id"] not in COURSE_IDS:
            raise ToolError("INVALID_ARGUMENTS", "unknown course_id", details={"field": "course_id"})
        if not isinstance(arguments["semester"], str) or not re.fullmatch(r"\d{3}-[12]", arguments["semester"]):
            raise ToolError("INVALID_ARGUMENTS", "semester must look like 116-1", details={"field": "semester"})
        if not isinstance(arguments["plan_note"], str) or len(arguments["plan_note"]) > 1000:
            raise ToolError("INVALID_ARGUMENTS", "plan_note must be 0-1000 characters", details={"field": "plan_note"})
        digest = arguments_digest(arguments)
        if not confirmed or confirmation_digest is None:
            raise ToolError(
                "CONFIRMATION_REQUIRED",
                "user confirmation is required before saving this planning draft",
                details={"request_id": request_id, "write_would_change_data": True,
                         "arguments_digest": digest},
            )
        if confirmation_digest != digest:
            raise ToolError(
                "CONFIRMATION_MISMATCH",
                "the confirmation does not match these write arguments",
                details={"request_id": request_id, "write_would_change_data": True},
            )

        payload = {
            "request_id": request_id,
            "course_id": arguments["course_id"],
            "semester": arguments["semester"],
            "plan_note": arguments["plan_note"].strip(),
        }
        with self._locked_store():
            records = self._load_records()
            existing = records.get(request_id)
            if existing:
                if existing["payload"] != payload:
                    raise ToolError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "request_id was already used with different write arguments",
                        details={"request_id": request_id},
                    )
                return {**_json_copy(existing["result"]), "replayed": True}

            draft_id = "draft-" + hashlib.sha256(request_id.encode("utf-8")).hexdigest()[:12]
            result = {
                "tool": "save_plan_draft",
                "write": True,
                "persisted": True,
                "draft_id": draft_id,
                "request_id": request_id,
                "status": "saved",
                "course_id": payload["course_id"],
                "semester": payload["semester"],
                "plan_note": payload["plan_note"],
                "registration_submitted": False,
                "replayed": False,
            }
            records[request_id] = {"payload": payload, "result": result}
            self._write_records(records)
            return result

    def _get_plan_draft_status(self, raw_arguments: Any) -> dict[str, Any]:
        arguments = _require_object(raw_arguments)
        _validate_keys(arguments, ("request_id",))
        if set(arguments) != {"request_id"}:
            raise ToolError("INVALID_ARGUMENTS", "get_plan_draft_status accepts only request_id")
        request_id = _validate_request_id(arguments["request_id"])
        with self._locked_store():
            record = self._load_records().get(request_id)
        if not record:
            return {"tool": "get_plan_draft_status", "request_id": request_id, "status": "not_found"}
        return {"tool": "get_plan_draft_status", "request_id": request_id, **_json_copy(record["result"])}

    def _load_records(self) -> dict[str, Any]:
        try:
            value = read_json(self.store_path, limit=MAX_STORED_BYTES)
        except (OSError, ValueError) as exc:
            raise ToolError(
                "WRITE_STORE_UNAVAILABLE",
                "could not read local plan-draft state",
                result_unknown=True,
            ) from exc
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ToolError("WRITE_STORE_UNAVAILABLE", "local plan-draft state is invalid", result_unknown=True)
        return value

    def _write_records(self, records: dict[str, Any]) -> None:
        try:
            atomic_json(self.store_path, records)
        except OSError as exc:
            raise ToolError(
                "WRITE_FAILED_UNKNOWN",
                "plan-draft write failed; query request status before retrying",
                result_unknown=True,
            ) from exc


def load_tool_host(root: Path | None = None, *, store_path: Path | str | None = None) -> ToolHost:
    root = root or Path(__file__).resolve().parents[1]
    corpus = json.loads((root / "data/corpus.json").read_text(encoding="utf-8"))
    registry = json.loads((root / "data/source_registry.json").read_text(encoding="utf-8"))
    from .past_corpus import with_current, with_past
    corpus, registry = with_past(with_current(corpus, registry), registry)
    return ToolHost(corpus, registry, store_path=store_path)
