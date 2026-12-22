"""Local record editor with versioned, private, authoritative storage."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .private_storage import (LOCAL_LOCK, MAX_BYTES, MAX_STORED_BYTES, atomic_json, json_bytes, locked,
                              private_path, refuse_symlinks)
from .record_snapshots import (ISTU_SOURCE, SOURCE, STATUSES, read_import_snapshot, read_istu_snapshot,
                               validate_istu_records, validate_records)

# How the student counts a course the rules cannot place.
CATEGORIES = {"general_education_elective", "professional_elective", "free_elective", "not_counted"}


class RecordConflict(ValueError):
    """The saved record revision changed before this mutation."""


def _row_id(source: str, row: dict) -> str:
    key = [source, row["term"], row.get("course_code"), row["title"], row["credits"]]
    return hashlib.sha256(json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()[:24]


def _parse(data: bytes) -> tuple[str, list[dict]]:
    if len(data) > MAX_BYTES:
        raise ValueError("JSON file is too large.")
    payload = json_bytes(data)
    if not isinstance(payload, dict) or set(payload) != {"records"}:
        raise ValueError("Expected only a records array.")
    rows = payload["records"]
    if not isinstance(rows, list):
        raise ValueError("Invalid record count.")
    if not rows or all(isinstance(row, dict) and set(row) == {"term", "course_code", "title", "credits", "status"} for row in rows):
        return SOURCE, validate_records(payload)
    return ISTU_SOURCE, validate_istu_records(rows)


def _document(source: str, rows: list[dict], version: int, captured_at: str) -> dict:
    return {"version": version, "state": "imported", "source": source,
            "captured_at": captured_at, "records": rows, "corrections": {}}


def _read_control(storage: Path) -> dict | None:
    refuse_symlinks(storage)
    if not storage.exists():
        return None
    with storage.open("rb") as stream:
        raw = stream.read(MAX_STORED_BYTES + 1)
    if len(raw) > MAX_STORED_BYTES:
        raise ValueError("Private data is too large.")
    data = json_bytes(raw)
    base = {"version", "state", "source", "captured_at", "records", "corrections"}
    if not isinstance(data, dict) or set(data) not in (base, base | {"categories"}):
        raise ValueError("Invalid managed records.")
    if type(data["version"]) is not int or data["version"] < 1 or data["state"] not in {"imported", "cleared"}:
        raise ValueError("Invalid managed records.")
    if data["state"] == "cleared":
        if (data["source"] is not None or data["captured_at"] is not None
                or data["records"] != [] or data["corrections"] != {}):
            raise ValueError("Invalid managed records.")
        return data
    source = data["source"]
    if source not in {SOURCE, ISTU_SOURCE} or not isinstance(data["captured_at"], str):
        raise ValueError("Invalid managed records.")
    if datetime.fromisoformat(data["captured_at"]).tzinfo is None:
        raise ValueError("Invalid managed records.")
    if source == SOURCE:
        validate_records({"records": data["records"]})
    else:
        validate_istu_records(data["records"])
    ids = {_row_id(source, row) for row in data["records"]}
    corrections = data["corrections"]
    if not isinstance(corrections, dict) or any(key not in ids or value not in STATUSES for key, value in corrections.items()):
        raise ValueError("Invalid managed records.")
    categories = data.get("categories", {})
    if not isinstance(categories, dict) or any(key not in ids or value not in CATEGORIES for key, value in categories.items()):
        raise ValueError("Invalid managed records.")
    return data


def _legacy(storage: Path) -> dict | None:
    imported = read_import_snapshot(storage.with_name("student_records.json"))
    if imported["status"] == "invalid":
        raise ValueError("Invalid legacy records.")
    if imported["status"] == "imported":
        return _document(SOURCE, imported["records"], 1, imported["imported_at"])
    snapshot = read_istu_snapshot(storage=storage.with_name("istu_records.json"))
    if snapshot["status"] == "invalid":
        raise ValueError("Invalid legacy records.")
    if snapshot["status"] == "imported":
        return _document(ISTU_SOURCE, snapshot["records"], 1, snapshot["captured_at"])
    return None


def _current(storage: Path) -> dict | None:
    current = _read_control(storage)
    if current is not None:
        return current
    current = _legacy(storage)
    if current is not None:
        atomic_json(storage, current)
    return current


def editor_payload(current: dict | None, *, partial_failure: bool = False) -> dict:
    if current is None or current["state"] == "cleared":
        result = {"status": "not_imported", "source": None, "captured_at": None,
                  "version": current["version"] if current else 0, "records": []}
    else:
        source = current["source"]
        result = {"status": "imported", "source": source, "captured_at": current["captured_at"],
                  "version": current["version"], "records": [
                      {"id": _row_id(source, row), "term": row["term"], "course_code": row.get("course_code"),
                       "title": row["title"], "credits": row["credits"],
                       "status": current["corrections"].get(_row_id(source, row), row.get("status", "unknown")),
                       "category": current.get("categories", {}).get(_row_id(source, row)),
                       "provenance": "user_reported" if _row_id(source, row) in current["corrections"] else source}
                      for row in current["records"]]}
    if partial_failure:
        result["partial_failure"] = True
    return result


def get_editor(*, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("managed_records.json")
    with locked(storage):
        try:
            return editor_payload(_current(storage))
        except (ValueError, OSError, TypeError, KeyError, AttributeError):
            return {"status": "invalid", "source": None, "captured_at": None,
                    "version": 0, "records": []}


def preview_import(data: bytes) -> dict:
    source, rows = _parse(data)
    preview = editor_payload(_document(source, rows, 0, datetime.now(timezone.utc).isoformat()))
    return {"preview_digest": hashlib.sha256(data).hexdigest(), "source": source,
            "record_count": len(rows), "records": preview["records"]}


def _expected(current: dict | None, expected_version: int) -> int:
    if type(expected_version) is not int or expected_version < 0:
        raise ValueError("Invalid expected version.")
    version = current["version"] if current else 0
    if version != expected_version:
        raise RecordConflict("Record version changed.")
    return version


def replace_import(data: bytes, *, preview_digest: str, expected_version: int,
                   storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("managed_records.json")
    source, rows = _parse(data)
    if not isinstance(preview_digest, str) or hashlib.sha256(data).hexdigest() != preview_digest:
        raise ValueError("Preview digest does not match the import.")
    with locked(storage):
        current = _current(storage)
        version = _expected(current, expected_version)
        updated = _document(source, rows, version + 1, datetime.now(timezone.utc).isoformat())
        # How a course counts does not change with a reimport; keep the student's choices.
        ids = {_row_id(source, row) for row in rows}
        kept = {key: value for key, value in (current or {}).get("categories", {}).items() if key in ids}
        if kept:
            updated["categories"] = kept
        atomic_json(storage, updated)
        return editor_payload(updated)


def set_category(record_id: str, category: str | None, *, expected_version: int,
                 storage: Path | None = None) -> dict:
    """Record how the student counts a course the rules cannot place; None clears it."""
    if storage is None:
        storage = private_path("managed_records.json")
    if type(record_id) is not str or (category is not None and category not in CATEGORIES):
        raise ValueError("Invalid record category update.")
    with locked(storage):
        current = _current(storage)
        version = _expected(current, expected_version)
        if current is None or current["state"] != "imported" or record_id not in {
            _row_id(current["source"], row) for row in current["records"]
        }:
            raise ValueError("Unknown record id.")
        categories = {key: value for key, value in current.get("categories", {}).items() if key != record_id}
        if category is not None:
            categories[record_id] = category
        updated = {**current, "version": version + 1, "categories": categories}
        atomic_json(storage, updated)
        return editor_payload(updated)


def set_status(record_id: str, status: str, *, expected_version: int,
               storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("managed_records.json")
    if type(record_id) is not str or type(status) is not str or status not in STATUSES:
        raise ValueError("Invalid record status update.")
    with locked(storage):
        current = _current(storage)
        version = _expected(current, expected_version)
        if current is None or current["state"] != "imported" or record_id not in {
            _row_id(current["source"], row) for row in current["records"]
        }:
            raise ValueError("Unknown record id.")
        updated = {**current, "version": version + 1, "corrections": {**current["corrections"], record_id: status}}
        atomic_json(storage, updated)
        return editor_payload(updated)


def remove_record(record_id: str, *, expected_version: int, storage: Path | None = None) -> dict:
    """Drop one row, such as a course the student withdrew from, and its correction."""
    if storage is None:
        storage = private_path("managed_records.json")
    if type(record_id) is not str:
        raise ValueError("Invalid record id.")
    with locked(storage):
        current = _current(storage)
        version = _expected(current, expected_version)
        if current is None or current["state"] != "imported":
            raise ValueError("Unknown record id.")
        kept = [row for row in current["records"] if _row_id(current["source"], row) != record_id]
        if len(kept) == len(current["records"]):
            raise ValueError("Unknown record id.")
        corrections = {key: value for key, value in current["corrections"].items() if key != record_id}
        updated = {**current, "version": version + 1, "records": kept, "corrections": corrections}
        if "categories" in current:
            updated["categories"] = {key: value for key, value in current["categories"].items() if key != record_id}
        atomic_json(storage, updated)
        return editor_payload(updated)


def clear_records(*, expected_version: int, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("managed_records.json")
    with locked(storage):
        current = _current(storage)
        version = _expected(current, expected_version)
        updated = {"version": version + 1, "state": "cleared", "source": None,
                   "captured_at": None, "records": [], "corrections": {}}
        atomic_json(storage, updated)
        partial = False
        for path in (storage.with_name("student_records.json"), storage.with_name("istu_records.json")):
            try:
                refuse_symlinks(path)
                path.unlink(missing_ok=True)
            except (OSError, ValueError):
                partial = True
        return editor_payload(updated, partial_failure=partial)


def legacy_changed(source: str, rows: list[dict], captured_at: str, *, storage: Path) -> None:
    """Called inside the shared lock after a successful CLI import."""
    try:
        current = _read_control(storage)
    except (ValueError, TypeError, KeyError, AttributeError):
        # An explicit CLI import can recover corrupt control data; stale editors must conflict.
        import secrets
        version = secrets.randbits(62) + 1
    else:
        version = current["version"] if current else 0
    atomic_json(storage, _document(source, rows, version + 1, captured_at))


def managed_snapshot(*, storage: Path | None = None) -> dict | None:
    """Read only the managed authority; None allows the older legacy reader."""
    if storage is None:
        storage = private_path("managed_records.json")
    with LOCAL_LOCK:
        refuse_symlinks(storage)
        if not storage.parent.exists():
            return None
        with locked(storage):
            try:
                return _read_control(storage)
            except (ValueError, OSError, TypeError, KeyError, AttributeError):
                return {"state": "invalid"}
