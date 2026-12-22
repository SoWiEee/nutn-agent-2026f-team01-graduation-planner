"""Bounded local storage for private, conditional semester plans."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import UUID
from urllib.parse import urlsplit
from typing import List, cast

from .semester_planner import (
    DEFAULT_PRIORITY_POLICY, TERM, _next_term, apply_plan_assignments, build_semester_plan,
    season_of, validate_priority_policy, verify_semester_plan,
)
from .private_storage import private_path
from .student_records import _json_bytes, _read_limited, _text
from .tool_use import COURSE_IDS, READ_COURSE_IDS


MAX_BYTES = 262_144
MAX_PLANS = 20
_LOCK = RLock()


class PlanConflict(ValueError):
    """The requested mutation conflicts with saved state or current sources."""


class PlanNotFound(LookupError):
    """The requested plan does not exist."""


def _id(value: object) -> str:
    if type(value) is not str:
        raise ValueError("id 必須是標準 UUID。")
    try:
        if str(UUID(value)) != value:
            raise ValueError
    except ValueError as exc:
        raise ValueError("id 必須是標準 UUID。") from exc
    return value


def _title(value: object) -> str:
    if not isinstance(value, str) or not _text(value, 100):
        raise ValueError("title 請填 1 至 100 個不含控制字元的字。")
    return value


def _learning_goal(value: object) -> str:
    if not isinstance(value, str) or (value and not _text(value.replace("\n", " "), 500)):
        raise ValueError("學習目標須為最多 500 個字，可換行但不能含其他控制字元。")
    return value


def _options(value: object) -> dict:
    required = {"max_credits", "term_count", "start_term", "completed_course_ids"}
    if not isinstance(value, dict) or not required <= set(value) or set(value) - (required | {"selected_course_ids", "priority_policy"}):
        raise ValueError("options 欄位不完整或包含不支援的欄位。")
    validate_priority_policy(value.get("priority_policy", DEFAULT_PRIORITY_POLICY))
    if type(value["max_credits"]) is not int or not 3 <= value["max_credits"] <= 24:
        raise ValueError("max_credits 請填 3 至 24 的整數。")
    if type(value["term_count"]) is not int or not 1 <= value["term_count"] <= 8:
        raise ValueError("term_count 請填 1 至 8 的整數。")
    if value["start_term"] is not None and (type(value["start_term"]) is not str or not TERM.fullmatch(value["start_term"])):
        raise ValueError("start_term 格式無效。")
    completed = value["completed_course_ids"]
    if (not isinstance(completed, list) or len(completed) > len(COURSE_IDS)
            or any(type(item) is not str or item not in COURSE_IDS for item in completed)
            or len(set(completed)) != len(completed)):
        raise ValueError("completed_course_ids 須為不重複的已索引課程。")
    selected = value.get("selected_course_ids", [])
    if (not isinstance(selected, list) or len(selected) > len(READ_COURSE_IDS)
            or any(type(item) is not str or item not in READ_COURSE_IDS for item in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("selected_course_ids 須為不重複的公開課程 ID。")
    result = {**value, "completed_course_ids": sorted(completed)}
    if "selected_course_ids" in value:
        result["selected_course_ids"] = sorted(selected)
    return result


def _assignments(value: object) -> dict:
    if not isinstance(value, dict) or any(type(key) is not str for key in value):
        raise ValueError("assignments 必須是課程與學期的對照物件。")
    if any(item is not None and type(item) is not str for item in value.values()):
        raise ValueError("assignments 的學期格式無效。")
    return dict(sorted(value.items()))


def _basis_version(value: object) -> str:
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("basis_version 格式無效。")
    return value


def _url(value: object) -> bool:
    if not isinstance(value, str) or not _text(value, 2048) or any(char.isspace() or char == "\\" for char in value):
        return False
    parsed = urlsplit(value)
    return parsed.scheme == "https" and parsed.hostname is not None and parsed.username is None and parsed.password is None


def _credits(value: object) -> bool:
    if type(value) not in (int, float):
        return False
    number = cast(int | float, value)
    return math.isfinite(number) and 0 <= number <= 30


def _course(course: object, *, unscheduled: bool) -> None:
    fields = {"course_key", "code", "title", "credits", "category", "basis",
              "record_status", "offerings", "eligible_semesters"}
    expected = fields | ({"reason"} if unscheduled else set())
    if not isinstance(course, dict) or set(course) - {"source", "curriculum_term"} != expected:
        raise ValueError
    public = course["basis"] == "public_catalog"
    if (not _text(course["title"], 120) or not _credits(course["credits"])
            or course["category"] not in {"professional_required", "professional_elective", "college_core", "general_education_core", "public_catalog"}
            or course["record_status"] not in {"no_matching_record", "reported_failed"}
            or course["basis"] not in {"exact_title_and_credits", "public_catalog"}
            or (course["code"] is not None and not _text(course["code"], 32))
            or (public and (course["category"] != "public_catalog" or
                            not isinstance(course["course_key"], str) or
                            not course["course_key"].startswith("public:") or
                            course["course_key"][7:] not in READ_COURSE_IDS))
            or (not public and (course["category"] == "public_catalog" or
                                course["course_key"] != f"{course['category']}:{course['code'] or course['title']}"))
            or (unscheduled and not _text(course["reason"], 250))):
        raise ValueError
    if public and "source" not in course:
        raise ValueError
    if "source" in course:
        source = course["source"]
        if (not isinstance(source, dict) or set(source) != {"title", "url", "version"}
                or not _text(source["title"], 200) or not _url(source["url"])
                or not _text(source["version"], 40)):
            raise ValueError
    offerings = course["offerings"]
    seasons = course["eligible_semesters"]
    if (not isinstance(offerings, list) or not isinstance(seasons, list)
            or seasons != sorted(set(seasons)) or any(value not in {"1", "2"} for value in seasons)):
        raise ValueError
    for row in offerings:
        if (not isinstance(row, dict) or set(row) != {"term", "course_code", "title", "credits", "detail_url"}
                or type(row["term"]) is not str or not TERM.fullmatch(row["term"])
                or not _text(row["course_code"], 32) or row["title"] != course["title"]
                or not _credits(row["credits"]) or row["credits"] != course["credits"]
                or not _url(row["detail_url"])):
            raise ValueError
    curriculum_term = course.get("curriculum_term", "")
    if curriculum_term != "" and (type(curriculum_term) is not str
                                  or not re.fullmatch(r"大[一二三四][上下]?", curriculum_term)):
        raise ValueError
    # Plans saved before the course table's terms were used have no curriculum_term.
    taught = {season for season in [season_of(curriculum_term)] if season}
    if seasons != sorted({row["term"].split("-")[1] for row in offerings} | taught):
        raise ValueError


def _snapshot(item: dict) -> None:
    plan = item["snapshot"]
    required = {"status", "basis_version", "cohort", "start_term", "max_credits", "term_count",
                "history_terms", "history_source", "terms", "pending_confirmation",
                "unscheduled", "unresolved_requirements", "warnings", "verification"}
    if not isinstance(plan, dict) or required - set(plan) or set(plan) - (required | {"selected_course_ids", "priority_policy", "excluded_reasons"}):
        raise ValueError
    options = item["options"]
    excluded = plan.get("excluded_reasons", {})
    if (not isinstance(excluded, dict) or set(excluded) - set(options.get("selected_course_ids") or [])
            or any(not _text(reason, 200) for reason in excluded.values())):
        raise ValueError
    if ("selected_course_ids" in options) != ("selected_course_ids" in plan):
        raise ValueError
    if "selected_course_ids" in options and plan["selected_course_ids"] != options["selected_course_ids"]:
        raise ValueError
    if validate_priority_policy(plan.get("priority_policy", DEFAULT_PRIORITY_POLICY)) != options.get("priority_policy", DEFAULT_PRIORITY_POLICY):
        raise ValueError
    if (plan["status"] != "conditional_preview" or plan["basis_version"] != item["basis_version"]
            or type(plan["cohort"]) is not int or not 100 <= plan["cohort"] <= 199
            or plan["start_term"] != options["start_term"]
            or plan["max_credits"] != options["max_credits"] or plan["term_count"] != options["term_count"]
            or not isinstance(plan["history_terms"], list)
            or not plan["history_terms"]
            or any(type(term) is not str or not TERM.fullmatch(term) for term in plan["history_terms"])
            or not isinstance(plan["history_source"], dict)
            or set(plan["history_source"]) != {"title", "url"}
            or not _text(plan["history_source"].get("title"), 200)
            or not _url(plan["history_source"].get("url"))
            or not isinstance(plan["terms"], list) or len(plan["terms"]) != options["term_count"]
            or not isinstance(plan["unscheduled"], list)
            or not isinstance(plan["pending_confirmation"], list)
            or not isinstance(plan["unresolved_requirements"], list)
            or not isinstance(plan["warnings"], list)
            or any(not _text(warning, 1000) for warning in plan["warnings"])):
        raise ValueError
    locations = {}
    expected_term = plan["start_term"]
    for term in plan["terms"]:
        if (not isinstance(term, dict) or set(term) != {"term", "status", "total_credits", "courses"}
                or term["term"] != expected_term or term["status"] != "conditional"
                or not _credits(term["total_credits"])
                or not isinstance(term["courses"], list)):
            raise ValueError
        expected_term = _next_term(expected_term)
        for course in term["courses"]:
            _course(course, unscheduled=False)
            if course["basis"] == "public_catalog" and course["course_key"][7:] not in options.get("selected_course_ids", []):
                raise ValueError
            locations[course["course_key"]] = term["term"]
        if term["total_credits"] != sum(course["credits"] for course in term["courses"]):
            raise ValueError
    for course in plan["unscheduled"]:
        _course(course, unscheduled=True)
        if course["basis"] == "public_catalog" and course["course_key"][7:] not in options.get("selected_course_ids", []):
            raise ValueError
        locations[course["course_key"]] = None
    if len(locations) != sum(len(term["courses"]) for term in plan["terms"]) + len(plan["unscheduled"]):
        raise ValueError
    if any(key not in locations or locations[key] != term for key, term in item["assignments"].items()):
        raise ValueError
    for row in plan["pending_confirmation"]:
        if (not isinstance(row, dict) or set(row) != {"course_key", "code", "title", "category", "status"}
                or not _text(row["title"], 120)
                or row["category"] not in {"professional_required", "professional_elective", "college_core", "general_education_core",
                                           "free_elective"}
                or row["status"] not in {"in_progress", "awaiting_confirmation"}
                or (row["code"] is not None and not _text(row["code"], 32))
                or row["course_key"] != f"{row['category']}:{row['code'] or row['title']}"):
            raise ValueError
    for row in plan["unresolved_requirements"]:
        if (not isinstance(row, dict) or set(row) != {"category", "required_credits", "status", "reason"}
                or any(not _text(row[key], 500) for key in ("category", "status", "reason"))
                or (row["required_credits"] is not None and (
                    type(row["required_credits"]) not in (int, float)
                    or not math.isfinite(row["required_credits"])
                    or not 0 <= row["required_credits"] <= 200))):
            raise ValueError
    verification = plan["verification"]
    if (not isinstance(verification, dict) or set(verification) != {"status", "checks"}
            or verification["status"] != "conditional" or not isinstance(verification["checks"], list)
            or any(not isinstance(check, dict) or set(check) != {"name", "status", "message"}
                   or not _text(check["name"], 100) or not _text(check["message"], 500)
                   for check in verification["checks"])):
        raise ValueError
    recalculated = verify_semester_plan(plan)
    if [(check["name"], check["status"]) for check in verification["checks"]] != [
        (check["name"], check["status"]) for check in recalculated["checks"]
    ] or recalculated["status"] != "conditional":
        raise ValueError


def plan_id(value: object) -> str:
    return _id(value)


def validate_saved_plan(plan: object) -> None:
    try:
        if not isinstance(plan, dict):
            raise ValueError
        _id(plan["id"])
        _title(plan["title"])
        _basis_version(plan["basis_version"])
        _options(plan["options"])
        _assignments(plan["assignments"])
        if type(plan["stale"]) is not bool or type(plan["revision"]) is not int or plan["revision"] < 1:
            raise ValueError
        # Checks duplicates, course facts, totals, terms, verification and
        # agreement with the already-applied assignments.
        _snapshot(plan)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise ValueError("已保存計畫的快照或安排無效，無法比較；未修改原計畫。") from None


class PlanStore:
    def __init__(self, storage: Path | None = None):
        self._storage = None if storage is None else Path(storage)

    @property
    def storage(self) -> Path:
        return private_path("semester_plans.json") if self._storage is None else self._storage

    def _safe_path(self) -> None:
        if any(part.is_symlink() for part in (self.storage, *self.storage.parents)):
            raise ValueError("私有規劃資料位置無效。")

    def _read(self) -> List[dict]:
        self._safe_path()
        if not self.storage.exists():
            return []
        try:
            data = _json_bytes(_read_limited(self.storage))
            if not isinstance(data, dict) or set(data) != {"version", "plans"} or data["version"] != 1:
                raise ValueError
            plans = data["plans"]
            if not isinstance(plans, list) or len(plans) > MAX_PLANS or any(
                not isinstance(item, dict) or set(item) not in ({
                    "id", "title", "revision", "created_at", "updated_at", "basis_version",
                    "options", "assignments", "snapshot", "request"
                }, {
                    "id", "title", "revision", "created_at", "updated_at", "basis_version",
                    "options", "assignments", "snapshot", "request", "learning_goal"
                }) for item in plans
            ):
                raise ValueError
            if len({_id(item["id"]) for item in plans}) != len(plans):
                raise ValueError
            for item in plans:
                _title(item["title"])
                _learning_goal(item.get("learning_goal", ""))
                _options(item["options"])
                _assignments(item["assignments"])
                _basis_version(item["basis_version"])
                if (type(item["revision"]) is not int or item["revision"] < 1
                        or not isinstance(item["request"], dict)
                        or not _text(item["created_at"], 40)
                        or not _text(item["updated_at"], 40)):
                    raise ValueError
                _snapshot(item)
            return plans
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise ValueError("私有規劃資料無法讀取；未覆寫原檔。") from exc

    def _write(self, plans: List[dict]) -> None:
        self._safe_path()
        if len(plans) > MAX_PLANS:
            raise ValueError("最多可儲存 20 份規劃。")
        try:
            for item in plans:
                _snapshot(item)
        except (ValueError, TypeError, KeyError, OverflowError):
            # One plan that cannot be read back would lock every saved plan.
            raise ValueError("這份計畫沒有通過保存前檢查，未寫入任何內容。請回到設定重新產生候選計畫再試。") from None
        data = json.dumps({"version": 1, "plans": plans}, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
        if len(data) > MAX_BYTES:
            raise ValueError("私有規劃總大小超過 256 KiB，請先刪除舊規劃。")
        self.storage.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._safe_path()
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="wb", dir=self.storage.parent, prefix=".semester-plans-", delete=False) as stream:
                temporary = Path(stream.name)
                os.chmod(temporary, 0o600)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.storage)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def _preview(options: dict, records: dict) -> dict:
        return build_semester_plan(records, **options)

    def _present(self, item: dict, records: dict, *, metadata: bool = False) -> dict:
        try:
            current = self._preview(item["options"], records)
            stale = current["basis_version"] != item["basis_version"]
        except (OSError, ValueError, KeyError, TypeError):
            stale = True
        fields = ("id", "title", "revision", "updated_at") if metadata else (
            "id", "title", "revision", "created_at", "updated_at", "basis_version",
            "options", "assignments", "snapshot"
        )
        result = {**{key: item[key] for key in fields}, "stale": stale}
        if not metadata:
            result["learning_goal"] = item.get("learning_goal", "")
        return result

    def create(self, payload: object, records: dict) -> dict:
        required = {"id", "title", "options", "basis_version", "assignments"}
        if not isinstance(payload, dict) or set(payload) not in (required, required | {"learning_goal"}):
            raise ValueError("建立規劃的欄位無效。")
        plan_id = _id(payload["id"])
        title = _title(payload["title"])
        learning_goal = _learning_goal(payload.get("learning_goal", ""))
        options = _options(payload["options"])
        assignments = _assignments(payload["assignments"])
        basis_version = _basis_version(payload["basis_version"])
        with _LOCK:
            plans = self._read()
            existing = next((item for item in plans if item["id"] == plan_id), None)
            if existing:
                if options["start_term"] is None:
                    options["start_term"] = existing["options"]["start_term"]
                request = {"id": plan_id, "title": title, "options": options,
                           "basis_version": basis_version, "assignments": assignments}
                if ({key: value for key, value in existing["request"].items() if key != "learning_goal"} != request
                        or existing["request"].get("learning_goal", "") != learning_goal):
                    raise PlanConflict("相同 id 已用於不同的規劃內容。")
                return self._present(existing, records)
            preview = self._preview(options, records)
            options["start_term"] = preview["start_term"]
            if basis_version != preview["basis_version"]:
                raise PlanConflict("規劃依據已變更，請重新產生候選計畫。")
            snapshot = apply_plan_assignments(preview, assignments)
            request = {"id": plan_id, "title": title, "options": options,
                       "basis_version": preview["basis_version"], "assignments": assignments,
                       "learning_goal": learning_goal}
            now = datetime.now(timezone.utc).isoformat()
            item = {**request, "revision": 1, "created_at": now, "updated_at": now,
                    "snapshot": snapshot, "request": request}
            plans.append(item)
            self._write(plans)
            return self._present(item, records)

    def list(self, records: dict) -> List[dict]:
        with _LOCK:
            return [self._present(item, records, metadata=True) for item in self._read()]

    def get(self, plan_id: str, records: dict) -> dict:
        _id(plan_id)
        with _LOCK:
            item = next((item for item in self._read() if item["id"] == plan_id), None)
            if item is None:
                raise PlanNotFound("找不到這份計畫。")
            return self._present(item, records)

    def compare(self, plan_a_id: str, plan_b_id: str, records: dict) -> dict:
        from .plan_comparison import compare_saved_plans  # plan_comparison imports this module
        try:
            plans = self.get(plan_a_id, records), self.get(plan_b_id, records)
        except PlanNotFound:
            raise PlanNotFound("找不到要比較的計畫。") from None
        return compare_saved_plans(*plans)

    def diff(self, plan_id: str, records: dict) -> dict:
        """Compare a saved snapshot with fresh sources without changing the saved plan."""
        _id(plan_id)
        with _LOCK:
            item = next((row for row in self._read() if row["id"] == plan_id), None)
            if item is None:
                raise PlanNotFound("找不到這份計畫。")
            try:
                preview = self._preview(item["options"], records)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise PlanConflict("規劃依據目前無法核對，請稍後重試。") from exc

            def courses(plan: dict) -> dict:
                return {course["course_key"]: course for term in plan["terms"] for course in term["courses"]} | {
                    course["course_key"]: course for course in plan["unscheduled"]}

            previous = courses(item["snapshot"])
            current = courses(preview)
            status_now = {f"{row['category']}:{row.get('code') or row['title']}": row["status"]
                          for row in records.get("requirement_checklist", [])}

            def summary(course: dict) -> dict:
                return {key: course[key] for key in ("course_key", "title", "record_status")}

            changes = {
                "added": [summary(current[key]) for key in sorted(current.keys() - previous.keys())],
                "removed": [summary(previous[key]) for key in sorted(previous.keys() - current.keys())],
                "status_changed": [
                    {"course_key": key, "title": previous[key]["title"],
                     "from": previous[key]["record_status"], "to": status_now.get(key, current.get(key, {}).get("record_status"))}
                    for key in sorted(previous) if status_now.get(key, current.get(key, {}).get("record_status"))
                    not in (None, previous[key]["record_status"])
                ],
                "invalid_placements": [],
            }
            terms = {term["term"]: term for term in preview["terms"]}
            totals = {term: 0 for term in terms}
            assignments = {}
            for key, term in sorted(item["assignments"].items()):
                reason = None
                if key not in current:
                    reason = "課程已不在目前候選清單。"
                elif term is not None and term not in terms:
                    reason = "原規劃學期已不在目前範圍。"
                elif term is not None and term.split("-")[1] not in current[key]["eligible_semesters"]:
                    reason = "該學期沒有可驗證的歷史開課依據。"
                elif term is not None and totals[term] + current[key]["credits"] > preview["max_credits"]:
                    reason = "保留安排會超過學分上限。"
                if reason:
                    changes["invalid_placements"].append({"course_key": key,
                                                          "title": previous[key]["title"],
                                                          "term": term, "reason": reason})
                    if key in current:
                        assignments[key] = None
                    continue
                assignments[key] = term
                if term is not None:
                    totals[term] += current[key]["credits"]

            for term in preview["terms"]:
                for course in term["courses"]:
                    key = course["course_key"]
                    if key in assignments:
                        continue
                    if totals[term["term"]] + course["credits"] <= preview["max_credits"]:
                        totals[term["term"]] += course["credits"]
                    else:
                        assignments[key] = None
            rebased = apply_plan_assignments(preview, assignments)
            original = {key: item[key] for key in (
                "id", "title", "revision", "created_at", "updated_at", "basis_version",
                "options", "assignments", "snapshot")}
            original["stale"] = preview["basis_version"] != item["basis_version"]
            original["learning_goal"] = item.get("learning_goal", "")
            return {"original": original, "preview": rebased, "assignments": dict(sorted(assignments.items())),
                    "changes": changes}

    def update(self, plan_id: str, payload: object, records: dict) -> dict:
        _id(plan_id)
        required = {"expected_revision", "basis_version", "title", "assignments"}
        if not isinstance(payload, dict) or set(payload) not in (required, required | {"learning_goal"}):
            raise ValueError("更新規劃的欄位無效。")
        revision = payload["expected_revision"]
        if type(revision) is not int or revision < 1:
            raise ValueError("expected_revision 必須是正整數。")
        title = _title(payload["title"])
        assignments = _assignments(payload["assignments"])
        basis_version = _basis_version(payload["basis_version"])
        if "learning_goal" in payload:
            _learning_goal(payload["learning_goal"])
        with _LOCK:
            plans = self._read()
            item = next((item for item in plans if item["id"] == plan_id), None)
            if item is None:
                raise PlanNotFound("找不到這份計畫。")
            learning_goal = payload.get("learning_goal", item.get("learning_goal", ""))
            try:
                current = self._preview(item["options"], records)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise PlanConflict("規劃依據目前無法核對，請重新產生候選計畫。") from exc
            if (item["basis_version"] != current["basis_version"]
                    or basis_version != item["basis_version"]):
                raise PlanConflict("規劃依據已變更，請重新產生候選計畫。")
            if revision != item["revision"]:
                if (revision == item["revision"] - 1 and title == item["title"]
                        and assignments == item["assignments"]
                        and learning_goal == item.get("learning_goal", "")):
                    return self._present(item, records)
                raise PlanConflict("規劃已被其他更新修改，請重新載入。")
            if (title == item["title"] and assignments == item["assignments"]
                    and learning_goal == item.get("learning_goal", "")):
                return self._present(item, records)
            snapshot = apply_plan_assignments(current, assignments)
            item.update(title=title, learning_goal=learning_goal, assignments=assignments, snapshot=snapshot,
                        revision=revision + 1, updated_at=datetime.now(timezone.utc).isoformat())
            self._write(plans)
            return self._present(item, records)

    def delete(self, plan_id: str) -> None:
        _id(plan_id)
        with _LOCK:
            plans = self._read()
            kept = [item for item in plans if item["id"] != plan_id]
            if len(kept) == len(plans):
                raise PlanNotFound("找不到這份計畫。")
            self._write(kept)
