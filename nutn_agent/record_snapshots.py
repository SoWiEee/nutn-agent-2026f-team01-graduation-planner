"""The two imported record formats: what a valid file looks like and how a stored snapshot is read."""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from .private_storage import clean_text, json_bytes, private_path, read_limited


SOURCE = "iSTU_user_export"
ISTU_SOURCE = "iSTU_student_page"
MAX_RECORDS = 500
FIELDS = {"term", "course_code", "title", "credits", "status"}
ISTU_FIELDS = {"term", "title", "credits"}
STATUSES = {"passed", "failed", "in_progress", "unknown"}
TERM = re.compile(r"[0-9]{3}-[12]\Z")


def validate_records(payload: object) -> list[dict]:
    if not isinstance(payload, dict) or set(payload) != {"records"}:
        raise ValueError("Expected only a records array.")
    rows = payload["records"]
    if not isinstance(rows, list) or len(rows) > MAX_RECORDS:
        raise ValueError("Invalid record count.")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("Record fields are invalid.")
        code = row["course_code"]
        if not (clean_text(row["term"], 5) and TERM.fullmatch(row["term"])):
            raise ValueError("Invalid term.")
        if not (clean_text(code, 32) and all(
            unicodedata.category(char)[0] in {"L", "N"} or char in "-_./"
            for char in code
        )):
            raise ValueError("Invalid course code.")
        if not clean_text(row["title"], 120):
            raise ValueError("Invalid course title.")
        credits = row["credits"]
        if type(credits) not in (int, float) or not 0 <= credits <= 30 or not math.isfinite(credits):
            raise ValueError("Invalid credits.")
        if not isinstance(row["status"], str) or row["status"] not in STATUSES:
            raise ValueError("Invalid status.")
        identity = (row["term"], code)
        if identity in seen:
            raise ValueError("Duplicate record.")
        seen.add(identity)
    return rows


def validate_istu_records(records: object) -> list[dict]:
    if not isinstance(records, list) or len(records) > MAX_RECORDS:
        raise ValueError("Invalid record count.")
    seen = set()
    for row in records:
        if not isinstance(row, dict) or set(row) != ISTU_FIELDS:
            raise ValueError("Record fields are invalid.")
        if not (clean_text(row["term"], 5) and TERM.fullmatch(row["term"])):
            raise ValueError("Invalid term.")
        if not clean_text(row["title"], 120):
            raise ValueError("Invalid course title.")
        credits = row["credits"]
        if type(credits) not in (int, float) or not 0 <= credits <= 30 or not math.isfinite(credits):
            raise ValueError("Invalid credits.")
        identity = (row["term"], row["title"])
        if identity in seen:
            raise ValueError("Duplicate record.")
        seen.add(identity)
    return records


def read_istu_snapshot(*, storage: Path | None = None) -> dict[str, Any]:
    if storage is None:
        storage = private_path("istu_records.json")
    result: dict[str, Any] = {"status": "not_imported", "captured_at": None, "records": []}
    if not storage.exists() and not storage.is_symlink():
        return result
    result["status"] = "invalid"
    try:
        if storage.parent.parent.is_symlink() or storage.parent.is_symlink() or storage.is_symlink():
            return result
        data = json_bytes(read_limited(storage))
        if not isinstance(data, dict) or set(data) != {"source", "captured_at", "records"} or data["source"] != ISTU_SOURCE:
            return result
        if not clean_text(data["captured_at"], 40) or datetime.fromisoformat(data["captured_at"]).tzinfo is None:
            return result
        rows = validate_istu_records(data["records"])
        return {"status": "imported", "captured_at": data["captured_at"], "records": rows}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return result


def read_import_snapshot(storage: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"status": "not_imported", "imported_at": None, "records": []}
    if not storage.exists() and not storage.is_symlink():
        return result
    result["status"] = "invalid"
    try:
        if storage.parent.parent.is_symlink() or storage.parent.is_symlink() or storage.is_symlink():
            return result
        data = json_bytes(read_limited(storage))
        if not isinstance(data, dict) or set(data) != {"source", "imported_at", "records"} or data["source"] != SOURCE:
            return result
        if not clean_text(data["imported_at"], 40):
            return result
        if datetime.fromisoformat(data["imported_at"]).tzinfo is None:
            return result
        rows = validate_records({"records": data["records"]})
        return {"status": "imported", "imported_at": data["imported_at"], "records": rows}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return result
