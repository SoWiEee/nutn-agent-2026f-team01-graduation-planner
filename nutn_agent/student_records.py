"""Validated local student record import and privacy-safe source summary."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PRIVATE_FILE = ROOT / ".local" / "private" / "student_records.json"
ISTU_PRIVATE_FILE = ROOT / ".local" / "private" / "istu_records.json"
SOURCE = "iSTU_user_export"
ISTU_SOURCE = "iSTU_student_page"
MAX_BYTES = 262_144
MAX_RECORDS = 500
FIELDS = {"term", "course_code", "title", "credits", "status"}
ISTU_FIELDS = {"term", "title", "credits"}
STATUSES = {"passed", "failed", "in_progress", "unknown"}
TERM = re.compile(r"[0-9]{3}-[12]\Z")


def _pairs(items: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("JSON contains duplicate fields.")
        result[key] = value
    return result


def _json_bytes(data: bytes) -> object:
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Invalid number.")))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Invalid UTF-8 JSON.") from None


def _text(value: object, limit: int) -> bool:
    return isinstance(value, str) and 0 < len(value) <= limit and value == value.strip() and all(
        unicodedata.category(char)[0] != "C" for char in value
    )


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
        if not (_text(row["term"], 5) and TERM.fullmatch(row["term"])):
            raise ValueError("Invalid term.")
        if not (_text(code, 32) and all(
            unicodedata.category(char)[0] in {"L", "N"} or char in "-_./"
            for char in code
        )):
            raise ValueError("Invalid course code.")
        if not _text(row["title"], 120):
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


def _read_limited(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("JSON file is too large.")
    return data


def _write_private(payload: dict, storage: Path, *, replace: bool) -> None:
    if storage.parent.parent.is_symlink() or storage.parent.is_symlink() or storage.is_symlink():
        raise ValueError("Private storage cannot be a symlink.")
    storage.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if storage.exists() and not replace:
        raise FileExistsError("A private import already exists; use --replace to overwrite it.")
    serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(serialized) > MAX_BYTES:
        raise ValueError("Normalized records are too large.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=storage.parent, prefix=".student-records-", delete=False) as stream:
            temporary = Path(stream.name)
            os.chmod(temporary, 0o600)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, storage)
        else:
            os.link(temporary, storage)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def import_records(input_path: Path, *, replace: bool = False, storage: Path = PRIVATE_FILE) -> int:
    """Import a normalized user-provided file, atomically preserving an existing import on error."""
    records = validate_records(_json_bytes(_read_limited(input_path)))
    payload = {"source": SOURCE, "imported_at": datetime.now(timezone.utc).isoformat(), "records": records}
    _write_private(payload, storage, replace=replace)
    return len(records)


def validate_istu_records(records: object) -> list[dict]:
    if not isinstance(records, list) or len(records) > MAX_RECORDS:
        raise ValueError("Invalid record count.")
    seen = set()
    for row in records:
        if not isinstance(row, dict) or set(row) != ISTU_FIELDS:
            raise ValueError("Record fields are invalid.")
        if not (_text(row["term"], 5) and TERM.fullmatch(row["term"])):
            raise ValueError("Invalid term.")
        if not _text(row["title"], 120):
            raise ValueError("Invalid course title.")
        credits = row["credits"]
        if type(credits) not in (int, float) or not 0 <= credits <= 30 or not math.isfinite(credits):
            raise ValueError("Invalid credits.")
        identity = (row["term"], row["title"])
        if identity in seen:
            raise ValueError("Duplicate record.")
        seen.add(identity)
    return records


def store_istu_snapshot(
    records: object,
    *,
    storage: Path = ISTU_PRIVATE_FILE,
    replace: bool = False,
) -> int:
    rows = validate_istu_records(records)
    payload = {"source": ISTU_SOURCE, "captured_at": datetime.now(timezone.utc).isoformat(), "records": rows}
    _write_private(payload, storage, replace=replace)
    return len(rows)


def read_istu_snapshot(*, storage: Path = ISTU_PRIVATE_FILE) -> dict:
    result = {"status": "not_imported", "captured_at": None, "records": []}
    if not storage.exists() and not storage.is_symlink():
        return result
    result["status"] = "invalid"
    try:
        if storage.parent.parent.is_symlink() or storage.parent.is_symlink() or storage.is_symlink():
            return result
        data = _json_bytes(_read_limited(storage))
        if not isinstance(data, dict) or set(data) != {"source", "captured_at", "records"} or data["source"] != ISTU_SOURCE:
            return result
        if not _text(data["captured_at"], 40) or datetime.fromisoformat(data["captured_at"]).tzinfo is None:
            return result
        rows = validate_istu_records(data["records"])
        return {"status": "imported", "captured_at": data["captured_at"], "records": rows}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return result


def student_records_payload(*, storage: Path = ISTU_PRIVATE_FILE) -> dict:
    snapshot = read_istu_snapshot(storage=storage)
    return {
        "status": snapshot["status"],
        "captured_at": snapshot["captured_at"],
        "records": snapshot["records"],
        "storage": "local_only",
    }


def private_summary(*, storage: Path = PRIVATE_FILE, mapping_path: Path | None = None) -> dict:
    result = {"status": "not_imported", "imported_at": None, "record_count": 0,
              "mapped_count": 0, "unmatched_count": 0, "source": SOURCE, "storage": "local_only"}
    snapshot = read_istu_snapshot(storage=storage.with_name("istu_records.json"))
    if snapshot["status"] == "imported":
        count = len(snapshot["records"])
        result.update(status="imported", imported_at=snapshot["captured_at"], record_count=count,
                      mapped_count=0, unmatched_count=count, source=ISTU_SOURCE)
        return result
    if not storage.exists() and not storage.is_symlink():
        if snapshot["status"] == "invalid":
            result["status"] = "invalid"
        return result
    result["status"] = "invalid"
    try:
        if storage.parent.parent.is_symlink() or storage.parent.is_symlink() or storage.is_symlink():
            return result
        data = _json_bytes(_read_limited(storage))
        if not isinstance(data, dict) or set(data) != {"source", "imported_at", "records"} or data["source"] != SOURCE:
            return result
        if not _text(data["imported_at"], 40):
            return result
        imported_at = datetime.fromisoformat(data["imported_at"])
        if imported_at.tzinfo is None:
            return result
        rows = validate_records({"records": data["records"]})
        mapping = json.loads((mapping_path or ROOT / "data/planning/course_code_map.json").read_text(encoding="utf-8"))
        known = {(item["offering_code"], item["term"]) for item in mapping["courses"]}
        matched = sum((row["course_code"], row["term"]) in known for row in rows)
        result.update(status="imported", imported_at=data["imported_at"], record_count=len(rows),
                      mapped_count=matched, unmatched_count=len(rows) - matched)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return result


def sources_payload(*, storage: Path = PRIVATE_FILE) -> dict:
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    status = json.loads((ROOT / "data/planning/official_data_status.json").read_text(encoding="utf-8"))
    rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
    mapping_path = ROOT / "data/planning/course_code_map.json"
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    return {
        "public_sources": [
            {"source_id": row["source_id"], "title": row["title"], "url": row["original_url"],
             "term": row["term"], "status": row["status"], "scope": row["validity"], "verified_at": None}
            for row in registry["sources"]
        ],
        "graduation_rules": {
            "status": status["graduation_rules"]["status"],
            "cohort": status["graduation_rules"]["applicable_cohort"],
            "verified_at": status["graduation_rules"]["verified_at"],
            "sources": list(rules["sources"].values()),
            "missing": status["graduation_rules"]["needed"],
        },
        "offering_history": status["offering_history"],
        "planned_term_offerings": status["planned_term_offerings"],
        "course_mapping": mapping["courses"],
        "private_record": private_summary(storage=storage, mapping_path=mapping_path),
    }
