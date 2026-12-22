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
from typing import Any, cast

from .private_storage import private_path


ROOT = Path(__file__).resolve().parents[1]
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


def import_records(input_path: Path, *, replace: bool = False, storage: Path | None = None) -> int:
    """Import a normalized user-provided file, atomically preserving an existing import on error."""
    if storage is None:
        storage = private_path("student_records.json")
    records = validate_records(_json_bytes(_read_limited(input_path)))
    from .record_manager import _legacy_changed, _locked
    payload = {"source": SOURCE, "imported_at": datetime.now(timezone.utc).isoformat(), "records": records}
    with _locked(storage.with_name("managed_records.json")):
        _write_private(payload, storage, replace=replace)
        _legacy_changed(SOURCE, records, payload["imported_at"], storage=storage.with_name("managed_records.json"))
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
    storage: Path | None = None,
    replace: bool = False,
) -> int:
    if storage is None:
        storage = private_path("istu_records.json")
    rows = validate_istu_records(records)
    from .record_manager import _legacy_changed, _locked
    payload = {"source": ISTU_SOURCE, "captured_at": datetime.now(timezone.utc).isoformat(), "records": rows}
    with _locked(storage.with_name("managed_records.json")):
        _write_private(payload, storage, replace=replace)
        _legacy_changed(ISTU_SOURCE, rows, payload["captured_at"], storage=storage.with_name("managed_records.json"))
    return len(rows)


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
        data = _json_bytes(_read_limited(storage))
        if not isinstance(data, dict) or set(data) != {"source", "captured_at", "records"} or data["source"] != ISTU_SOURCE:
            return result
        if not _text(data["captured_at"], 40) or datetime.fromisoformat(data["captured_at"]).tzinfo is None:
            return result
        rows = validate_istu_records(data["records"])
        return {"status": "imported", "captured_at": data["captured_at"], "records": rows}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return result


def _read_import_snapshot(storage: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"status": "not_imported", "imported_at": None, "records": []}
    if not storage.exists() and not storage.is_symlink():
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
        if datetime.fromisoformat(data["imported_at"]).tzinfo is None:
            return result
        rows = validate_records({"records": data["records"]})
        return {"status": "imported", "imported_at": data["imported_at"], "records": rows}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return result


def _map_records(rows: list[dict], *, has_status: bool) -> tuple[list[dict], dict]:
    rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
    mapping = json.loads((ROOT / "data/planning/course_code_map.json").read_text(encoding="utf-8"))
    # The school checklist the student follows supersedes parts of the 112 table; keep the
    # official file intact and apply those reported changes here.
    amendments = json.loads((ROOT / "data/planning/cohort_amendments_112.json").read_text(encoding="utf-8"))
    removed = {item["code"] for item in amendments["removed_required"]}
    credit_override = {item["code"]: item["credits"] for item in amendments["credit_overrides"]}
    alias_code = {item["title"]: item["code"] for item in amendments["title_aliases"]}
    catalog: list[dict[str, Any]] = [
        {**row, "credits": credit_override.get(row["code"], row["credits"]),
         "requirement_type": "professional_required", "requirement_id": row["code"]}
        for row in rules["required_professional_courses"]["courses"] if row["code"] not in removed
    ] + [
        {**row, "requirement_type": "professional_elective", "requirement_id": row["code"]}
        for row in rules.get("professional_elective_courses", [])
    ] + [
        {"code": None, "title_zh": row["title"], "credits": row["credits"],
         "requirement_type": "professional_elective", "requirement_id": f"professional_elective:{row['title']}"}
        for row in amendments["additional_professional_electives"]
    ] + [
        {"code": None, "title_zh": row["title"], "credits": row["credits"],
         "requirement_type": "free_elective", "requirement_id": f"free_elective:{row['title']}"}
        for row in amendments["free_elective_courses"]
    ] + [
        {"code": None, "title_zh": row["title"], "credits": row["credits"],
         "requirement_type": "college_core", "requirement_id": f"college_core:{row['title']}"}
        for row in rules["credit_requirements"]["college_core"]["courses"]
    ] + [
        {"code": None, "title_zh": row["title"], "credits": row["credits"],
         "requirement_type": "general_education_core", "requirement_id": f"general_education_core:{row['title']}"}
        for row in rules["credit_requirements"]["general_education"]["core_courses"]
    ]
    by_code = {row["code"]: row for row in catalog if row["code"]}
    by_title_and_credits: dict[tuple[str, float], list[dict]] = {}
    by_title: dict[str, list[dict]] = {}
    for course in catalog:
        by_title_and_credits.setdefault((course["title_zh"], course["credits"]), []).append(course)
        by_title.setdefault(course["title_zh"], []).append(course)
    offering_map = {
        (item["offering_code"], item["term"]): item
        for item in mapping["courses"]
        if item["status"] == "exact_title_credit" and item["curriculum_code"] in by_code
    }

    mapped: list[dict[str, Any]] = []
    seen_passed: set[str] = set()
    series_credits: dict[str, dict[str, float]] = {}
    assigned_credits: dict[str, float] = {}
    requirement_states = {course["requirement_id"]: "no_matching_record" for course in catalog}
    other_credits: dict[str, dict] = {}
    for row in rows:
        status = row.get("status", "unknown") if has_status else "unknown"
        matches = by_title_and_credits.get((row["title"], row["credits"]), [])
        course: dict[str, Any] | None = matches[0] if len(matches) == 1 else None
        basis = "exact_title_and_credits"
        aliased = by_code.get(alias_code.get(row["title"], ""))
        if not course and aliased and aliased["credits"] == row["credits"]:
            course, basis = aliased, "school_checklist_alias"
        # Core general education is taken as a series: 中文閱讀與書寫(一)(二), 英文B(一)(二), 體育(一)(二).
        series = [core for core in catalog if core["requirement_type"] == "general_education_core"
                  and row["title"] != core["title_zh"] and row["title"].startswith(core["title_zh"])]
        if not course and len(series) == 1:
            course, basis = series[0], "general_education_core_series"
        if has_status:
            offering = offering_map.get((row.get("course_code"), row["term"]))
            offered_course = by_code.get(offering["curriculum_code"]) if offering else None
            if offered_course and offered_course["title_zh"] == row["title"] and offered_course["credits"] == row["credits"]:
                course = offered_course
                basis = "offering_code_term_title_and_credits"
        if not course and row.get("category"):
            # The rules cannot place this course; the student said how it counts.
            course = {"code": None, "title_zh": row["title"], "credits": row["credits"],
                      "requirement_type": row["category"], "requirement_id": f"user_assigned:{row['category']}"}
            basis = "user_assigned"
            if status == "passed" and row["category"] != "not_counted":
                assigned_credits[row["category"]] = assigned_credits.get(row["category"], 0) + row["credits"]
        same_title = by_title.get(row["title"]) or ([aliased] if aliased else [])
        if not course and status != "failed":
            for candidate in same_title:
                known = other_credits.get(candidate["requirement_id"])
                if candidate["requirement_type"] == "professional_required" and (
                        not known or known["term"] <= row["term"]):
                    other_credits[candidate["requirement_id"]] = {"term": row["term"], "credits": row["credits"]}
        match_status = "matched" if course else ("ambiguous" if len(matches) > 1 else "unmatched")
        if course and basis != "user_assigned":
            requirement_id = course["requirement_id"]
            state = {"passed": "reported_passed", "failed": "reported_failed",
                     "in_progress": "in_progress", "unknown": "awaiting_confirmation"}[status]
            priority = {"no_matching_record": 0, "awaiting_confirmation": 1,
                        "reported_failed": 2, "in_progress": 3, "reported_passed": 4}
            if basis == "general_education_core_series":
                series_credits.setdefault(requirement_id, {"passed": 0, "open": 0})
                series_credits[requirement_id]["passed" if status == "passed" else "open"] += row["credits"]
            elif priority[state] > priority[requirement_states[requirement_id]]:
                requirement_states[requirement_id] = state
            if status == "passed" and basis != "general_education_core_series":
                seen_passed.add(requirement_id)
        mapped.append({
            "term": row["term"],
            "title": row["title"],
            "credits": row["credits"],
            "record_status": status,
            "match_status": match_status,
            "curriculum_match": ({
                "code": course["code"],
                "title": course["title_zh"],
                "category": course["requirement_type"],
                "requirement_id": course["requirement_id"],
                "basis": basis,
            } if course else None),
            "credit_mismatch_candidates": ([
                {"code": candidate["code"], "title": candidate["title_zh"], "credits": candidate["credits"]}
                for candidate in same_title
            ] if not course else []),
        })

    # A series counts once its passed parts reach the required credits.
    for requirement_id, credits in series_credits.items():
        required = next(course["credits"] for course in catalog if course["requirement_id"] == requirement_id)
        if credits["passed"] >= required:
            requirement_states[requirement_id] = "reported_passed"
            seen_passed.add(requirement_id)
        elif credits["open"]:
            requirement_states[requirement_id] = "in_progress"

    # The same required course taken with other credits (數位系統實驗 ran with 3 in 114-2): only the
    # department can say whether it counts, so it is neither counted nor planned again.
    other_credits = {requirement_id: taken for requirement_id, taken in other_credits.items()
                     if requirement_states[requirement_id] in {"no_matching_record", "reported_failed"}}
    requirement_states.update(dict.fromkeys(other_credits, "awaiting_confirmation"))

    def progress(requirement_type: str, required_credits: int, extra: float = 0) -> dict:
        courses = [course for course in catalog if course["requirement_type"] == requirement_type
                   and course["requirement_id"] in seen_passed]
        return {
            "completed_credits": sum(course["credits"] for course in courses) + extra,
            "completed_courses": len(courses),
            "required_credits": required_credits,
        }

    credit_rules = rules["credit_requirements"]
    requirement_checklist = [
        {
            "code": course["code"],
            "title": course["title_zh"],
            "credits": course["credits"],
            "category": course["requirement_type"],
            "status": requirement_states[course["requirement_id"]],
            **({"taken": other_credits[course["requirement_id"]]} if course["requirement_id"] in other_credits else {}),
        }
        for course in catalog
    ]

    summary = {
        "record_count": len(rows),
        "mapped_count": sum(row["curriculum_match"] is not None for row in mapped),
        "unmatched_count": sum(row["curriculum_match"] is None for row in mapped),
        "pending_status_count": sum(row["record_status"] == "unknown" for row in mapped),
        "reported_passed_count": sum(
            row["record_status"] == "passed" and row["curriculum_match"] is not None
            for row in mapped
        ),
    }
    progress_data = {
        "professional_required": progress("professional_required",
                                          amendments["professional_required_minimum_credits"]["credits"]),
        "professional_elective": progress("professional_elective", credit_rules["professional_elective"]["minimum_credits"],
                                          extra=assigned_credits.get("professional_elective", 0)),
        "college_core": progress("college_core", credit_rules["college_core"]["minimum_credits"]),
        "general_education_core": progress("general_education_core", credit_rules["general_education"]["core_required_credits"]),
    }
    # Professional elective credits past their minimum flow into free electives.
    elective = progress_data["professional_elective"]
    overflow = max(0, elective["completed_credits"] - elective["required_credits"])
    named = progress("free_elective", 0, extra=assigned_credits.get("free_elective", 0))
    # Each credit counts once: the overflow is shown under free electives, not twice.
    elective["completed_credits"] -= overflow
    elective["to_free_elective"] = overflow
    progress_data["free_elective"] = {
        "completed_credits": overflow + named["completed_credits"],
        "completed_courses": named["completed_courses"],
        "required_credits": credit_rules["free_elective"]["minimum_credits"],
        "from_professional_elective": overflow,
    }
    general = credit_rules["general_education"]
    if "general_education_elective" in {row["curriculum_match"]["category"] for row in mapped if row["curriculum_match"]}:
        progress_data["general_education_elective"] = {
            "completed_credits": assigned_credits.get("general_education_elective", 0),
            "completed_courses": 0,
            "required_credits": general["domain_elective_minimum_credits"],
        }
    unresolved_requirements = [
        {"category": "general_education_electives", "required_credits": credit_rules["general_education"]["domain_elective_minimum_credits"],
         "status": "needs_official_course_domain_mapping",
         "reason": f"已計入你歸類為通識的課程；至少 {general['minimum_distinct_domains']} 個領域仍需依學校清單核對。"
         if "general_education_elective" in progress_data else "需核對各課程的通識領域與採計資格。"},
        {"category": "free_electives", "required_credits": credit_rules["free_elective"]["minimum_credits"],
         "status": "needs_official_course_mapping",
         "reason": "自由選修已計入專業選修超出門檻的學分；其他未對照課程能否採計，需人工核對。"},
        {"category": "field_programs", "required_credits": None, "status": "unresolved",
         "reason": "112 學程可採計課程清單尚未核定。"},
        {"category": "noncredit_conditions", "required_credits": None, "status": "awaiting_confirmation",
         "reason": "英語、通識護照、學術倫理及操行須依官方紀錄確認。"},
    ]
    return mapped, {
        "summary": summary,
        "progress": progress_data,
        "requirement_checklist": requirement_checklist,
        "unresolved_requirements": unresolved_requirements,
    }


def student_records_payload(
    *, storage: Path | None = None, normalized_storage: Path | None = None,
) -> dict:
    if storage is None:
        storage = private_path("istu_records.json")
    normalized_storage = normalized_storage or storage.with_name("student_records.json")
    from .record_manager import managed_snapshot, _editor
    managed = managed_snapshot(storage=normalized_storage.with_name("managed_records.json"))
    if managed is not None:
        if managed["state"] == "imported":
            editor = _editor(managed)
            rows = [
                {**raw, "status": shown["status"], "category": shown["category"]}
                for raw, shown in zip(managed["records"], editor["records"])
            ]
            mapped, details = _map_records(rows, has_status=True)
            for item, shown in zip(mapped, editor["records"]):
                item.update(id=shown["id"], course_code=shown["course_code"], provenance=shown["provenance"])
            return {"status": "imported", "source": managed["source"],
                    "captured_at": managed["captured_at"], "version": managed["version"],
                    "records": mapped, **details, "storage": "local_only"}
        state = "invalid" if managed["state"] == "invalid" else "not_imported"
        mapped, details = _map_records([], has_status=False)
        return {"status": state, "source": None, "captured_at": None,
                "version": managed.get("version", 0), "records": mapped, **details, "storage": "local_only"}
    imported = _read_import_snapshot(normalized_storage)
    if imported["status"] == "imported":
        records, details = _map_records(imported["records"], has_status=True)
        return {
            "status": "imported", "source": SOURCE, "captured_at": imported["imported_at"],
            "records": records, **details, "storage": "local_only",
        }
    snapshot = read_istu_snapshot(storage=storage)
    if imported["status"] == "invalid":
        snapshot = {"status": "invalid", "captured_at": None, "records": []}
    records, details = _map_records(cast(list[dict], snapshot["records"]), has_status=False)
    return {
        "status": snapshot["status"], "source": ISTU_SOURCE if snapshot["status"] == "imported" else None,
        "captured_at": snapshot["captured_at"], "records": records, **details, "storage": "local_only",
    }


def private_summary(*, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("student_records.json")
    result = {"status": "not_imported", "imported_at": None, "record_count": 0,
              "mapped_count": 0, "unmatched_count": 0, "pending_status_count": 0,
              "reported_passed_count": 0, "source": SOURCE, "storage": "local_only"}
    payload = student_records_payload(storage=storage.with_name("istu_records.json"), normalized_storage=storage)
    result.update(status=payload["status"], imported_at=payload["captured_at"],
                  record_count=payload["summary"]["record_count"],
                  mapped_count=payload["summary"]["mapped_count"],
                  unmatched_count=payload["summary"]["unmatched_count"],
                  pending_status_count=payload["summary"]["pending_status_count"],
                  reported_passed_count=payload["summary"]["reported_passed_count"],
                  source=payload["source"] or SOURCE)
    return result


def sources_payload(*, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("student_records.json")
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    status = json.loads((ROOT / "data/planning/official_data_status.json").read_text(encoding="utf-8"))
    rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
    mapping = json.loads((ROOT / "data/planning/course_code_map.json").read_text(encoding="utf-8"))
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
        "private_record": private_summary(storage=storage),
    }
