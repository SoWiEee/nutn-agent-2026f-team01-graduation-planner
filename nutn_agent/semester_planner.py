"""Conditional multi-semester candidates grounded in local rules and public history."""

from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, cast

from .past_corpus import with_past
from .tool_use import COURSE_IDS, READ_COURSE_IDS


ROOT = Path(__file__).resolve().parents[1]
TERM = re.compile(r"[0-9]{3}-[12]\Z")
PriorityPolicy = Literal["required_first", "selected_first"]
DEFAULT_PRIORITY_POLICY: PriorityPolicy = "required_first"


def validate_priority_policy(value: object) -> PriorityPolicy:
    if type(value) is not str or value not in {"required_first", "selected_first"}:
        raise ValueError("priority_policy 須為 required_first 或 selected_first。")
    return value


def _next_term(term: str) -> str:
    year, semester = (int(value) for value in term.split("-"))
    return f"{year}-2" if semester == 1 else f"{year + 1}-1"


def season_of(curriculum_term: str) -> str | None:
    """The semester a 112 course table entry such as 「大一上」 names; 「大三」 names none."""
    return {"上": "1", "下": "2"}.get(curriculum_term[-1:])


def _official_term(curriculum_term: str, cohort: int) -> str:
    """The academic term 「大二下」 falls in for one cohort; a bare year starts in its first semester."""
    year = cohort + "一二三四".index(curriculum_term[1])
    return f"{year}-{season_of(curriculum_term) or '1'}"


def other_credits_text(row: dict) -> str:
    """Why a required course the student took is still unconfirmed: it ran with other credits."""
    return (f"「{row['title']}」你在 {row['taken']['term']} 修的是 {row['taken']['credits']} 學分，"
            f"課程表列 {row['credits']} 學分，能否採計請先問系辦。")


def record_reasons(records: dict) -> dict:
    labels = {"reported_passed": "已回報通過", "in_progress": "正在修習",
              "awaiting_confirmation": "修課狀態待確認"}
    reasons = {(row["title"], row["credits"]): (
                f"你修過的是 {row['taken']['credits']} 學分版，能否採計待確認" if row.get("taken") else labels[row["status"]])
            for row in records.get("requirement_checklist", []) if row.get("status") in labels}
    for row in records.get("records", []):
        if row.get("record_status") == "passed":
            reasons[row["title"], row["credits"]] = "已回報通過"
    return reasons


def taken_reason(records: dict, course_id: str) -> str:
    """Why the planner would leave this course out, or an empty string when it can be scheduled."""
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    if course_id.startswith("past:"):
        registry = with_past({"chunks": []}, registry)[1]
    reasons = record_reasons(records)
    return next((reasons.get((row["course_title"], row["credits"]), "") for row in registry["sources"]
                 if row["course_id"] == course_id and row.get("status") == "active_for_fixture"), "")


def build_semester_plan_from_request(records: dict, data: dict) -> dict:
    if set(data) - {"max_credits", "term_count", "start_term", "selected_course_ids", "priority_policy"}:
        raise ValueError("規劃參數包含不支援的欄位。")
    return build_semester_plan(
        records,
        max_credits=data.get("max_credits", 15),
        term_count=data.get("term_count", 6),
        start_term=data.get("start_term"),
        selected_course_ids=data.get("selected_course_ids"),
        priority_policy=data.get("priority_policy", DEFAULT_PRIORITY_POLICY),
    )


def build_semester_plan(
    student_records: dict,
    *,
    max_credits: int = 15,
    term_count: int = 6,
    start_term: str | None = None,
    history: dict | None = None,
    completed_course_ids: list[str] | tuple[str, ...] = (),
    selected_course_ids: list[str] | tuple[str, ...] | None = None,
    priority_policy: PriorityPolicy = DEFAULT_PRIORITY_POLICY,
) -> dict:
    priority_policy = validate_priority_policy(priority_policy)
    if type(max_credits) is not int or not 3 <= max_credits <= 24:
        raise ValueError("max_credits 請填 3 至 24 的整數。")
    if type(term_count) is not int or not 1 <= term_count <= 8:
        raise ValueError("term_count 請填 1 至 8 的整數。")
    if (not isinstance(completed_course_ids, (list, tuple))
            or len(completed_course_ids) > len(COURSE_IDS)
            or any(type(course_id) is not str or course_id not in COURSE_IDS for course_id in completed_course_ids)
            or len(set(completed_course_ids)) != len(completed_course_ids)):
        raise ValueError("completed_course_ids 須為不重複的已索引課程。")
    if selected_course_ids is not None and (
        not isinstance(selected_course_ids, (list, tuple))
        or len(selected_course_ids) > len(READ_COURSE_IDS)
        or any(type(course_id) is not str or course_id not in READ_COURSE_IDS for course_id in selected_course_ids)
        or len(set(selected_course_ids)) != len(selected_course_ids)
    ):
        raise ValueError("selected_course_ids 須為不重複的公開課程 ID。")

    if history is None:
        history = json.loads((ROOT / "data/planning/course_offerings_history.json").read_text(encoding="utf-8"))
    rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
    offerings = history.get("offerings", [])
    terms = sorted({item["term"] for item in offerings if isinstance(item.get("term"), str) and TERM.fullmatch(item["term"])})
    if not terms:
        raise ValueError("沒有可用的官方歷年開課資料。")
    if start_term is None:
        start_term = _next_term(terms[-1])
    if not isinstance(start_term, str) or not TERM.fullmatch(start_term):
        raise ValueError("start_term 格式須為三位數學年度及學期，例如 115-2。")
    resolved_start_term = start_term
    semesters = []
    for _ in range(term_count):
        semesters.append(start_term)
        start_term = _next_term(start_term)

    checklist = student_records.get("requirement_checklist", [])
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    if selected_course_ids and any(course_id.startswith("past:") for course_id in selected_course_ids):
        # Courses with no syllabus this term are chosen by their latest earlier syllabus.
        registry = with_past({"chunks": []}, registry)[1]
    excluded_titles = {
        (row["course_title"], row["credits"])
        for row in registry["sources"] if row["course_id"] in completed_course_ids
    }
    offerings_by_title_credits = {}
    for row in offerings:
        offerings_by_title_credits.setdefault((row["title"], row["credits"]), []).append(row)
    eligible = [item for item in checklist if (item.get("title"), item.get("credits")) not in excluded_titles and item.get("category") in {
        "professional_required", "college_core", "general_education_core"
    } and item.get("status") in {"no_matching_record", "reported_failed"}]
    pending_confirmation = [
        {"course_key": f"{item['category']}:{item.get('code') or item['title']}",
         "code": item.get("code"), "title": item["title"], "category": item["category"],
         "status": item["status"]}
        for item in checklist if item.get("status") in {"in_progress", "awaiting_confirmation"}
    ]

    elective_rule = rules["credit_requirements"]["professional_elective"]
    elective_progress = student_records.get("progress", {}).get("professional_elective", {})
    elective_need = max(0, elective_rule["minimum_credits"] - elective_progress.get("completed_credits", 0))
    electives = [item for item in checklist if (item.get("title"), item.get("credits")) not in excluded_titles
                 and item.get("category") == "professional_elective"
                 and item.get("status") in {"no_matching_record", "reported_failed"}
                 and offerings_by_title_credits.get((item["title"], item["credits"]))]
    selected_electives = []
    planned_elective_credits = 0
    for item in electives:
        if planned_elective_credits >= elective_need:
            break
        selected_electives.append(item)
        planned_elective_credits += item["credits"]
    eligible.extend(selected_electives)

    by_rule: dict[str, dict[str, Any]] = {}
    for item in eligible:
        observed = offerings_by_title_credits.get((item["title"], item["credits"]), [])
        course_key = f"{item['category']}:{item.get('code') or item['title']}"
        by_rule.setdefault(course_key, {
            "course_key": course_key,
            "code": item.get("code"), "title": item["title"], "credits": item["credits"],
            "category": item["category"], "basis": "exact_title_and_credits",
            "record_status": item["status"], "offerings": observed,
            "eligible_semesters": sorted({row["term"].split("-")[1] for row in observed}),
        })

    excluded_reasons = {}
    if selected_course_ids:
        catalog = {row["course_id"]: row for row in registry["sources"] if row.get("status") == "active_for_fixture"}
        blocked = record_reasons(student_records)
        for course_id in sorted(selected_course_ids):
            row = catalog.get(course_id)
            if row is None:
                raise ValueError("所選公開課程來源目前不可用。")
            pair = (row["course_title"], row["credits"])
            if course_id in completed_course_ids or pair in blocked:
                excluded_reasons[course_id] = ("已列為修畢，無需重排。" if course_id in completed_course_ids
                                               else blocked[pair] + "，不重複排入。")
                continue
            source = {"title": row["title"], "url": row["original_url"], "version": row["term"]}
            mapped = next((course for course in by_rule.values()
                           if (course["title"], course["credits"]) == pair), None)
            if mapped is None:
                rule = next((item for item in checklist
                             if (item.get("title"), item.get("credits")) == pair
                             and item.get("category") in {"professional_required", "professional_elective",
                                                          "college_core", "general_education_core"}
                             and item.get("status") in {"no_matching_record", "reported_failed"}), None)
                if rule is not None:
                    observed = offerings_by_title_credits.get(pair, [])
                    key = f"{rule['category']}:{rule.get('code') or rule['title']}"
                    mapped = by_rule.setdefault(key, {
                        "course_key": key, "code": rule.get("code"), "title": rule["title"],
                        "credits": rule["credits"], "category": rule["category"],
                        "basis": "exact_title_and_credits", "record_status": rule["status"],
                        "offerings": observed,
                        "eligible_semesters": sorted({offering["term"].split("-")[1] for offering in observed}),
                    })
            if mapped is not None:
                mapped.setdefault("source", source)
                continue
            observed = offerings_by_title_credits.get(pair, [])
            by_rule[f"public:{course_id}"] = {
                "course_key": f"public:{course_id}", "code": row["course_code"],
                "title": row["course_title"], "credits": row["credits"],
                "category": "public_catalog", "basis": "public_catalog",
                "record_status": "no_matching_record", "offerings": observed,
                "eligible_semesters": sorted({offering["term"].split("-")[1] for offering in observed}),
                "source": source,
            }

    # The 112 course table fixes when each required course is taught, so classmates share one order.
    taught = {row["code"]: row["term"] for row in
              [*rules["required_professional_courses"]["courses"], *rules["professional_elective_courses"]]}
    for course in by_rule.values():
        curriculum_term = taught.get(course["code"]) if course["basis"] != "public_catalog" else None
        if curriculum_term:
            course["curriculum_term"] = curriculum_term
            season = season_of(curriculum_term)
            course["eligible_semesters"] = sorted({*course["eligible_semesters"], *([season] if season else [])})
    cohort = rules["entry_academic_year"]
    official = {key: _official_term(course["curriculum_term"], cohort)
                for key, course in by_rule.items() if "curriculum_term" in course}
    key_by_title = {course["title"]: key for key, course in by_rule.items()}
    earlier_part = {key: key_by_title.get(course["title"].replace("(二)", "(一)"))
                    for key, course in by_rule.items() if course["title"].endswith("(二)")}
    asked_for = {(row["course_title"], row["credits"])
                 for row in registry["sources"] if row["course_id"] in (selected_course_ids or ())}

    remaining = list(by_rule.values())
    if priority_policy == "selected_first" and selected_course_ids:
        remaining.sort(key=lambda course: (course["title"], course["credits"]) not in asked_for)
    selected_first = priority_policy == "selected_first"
    plan_terms = []
    planned_earlier: set[str] = set()
    for term in semesters:
        semester_number = term.split("-")[1]
        selected = []
        total: int | float = 0
        # Courses taught this term come first; overdue ones fill the credits that are left.
        for course in sorted(remaining, key=lambda item: (
            selected_first and (item["title"], item["credits"]) not in asked_for,
            official.get(item["course_key"]) != term,
        )):
            credits = cast(int | float, course["credits"])
            key = course["course_key"]
            # Choosing a course may bring an elective forward; a required one only under selected_first.
            may_come_early = (course["title"], course["credits"]) in asked_for and (
                selected_first or course["category"] != "professional_required")
            if official.get(key, term) > term and not may_come_early:
                continue
            if earlier_part.get(key) and earlier_part[key] not in planned_earlier:
                continue
            # A one-off extra section (線性代數 in 114-2) is a manual choice, not the default season.
            season = season_of(course.get("curriculum_term", ""))
            if semester_number not in ([season] if season else course["eligible_semesters"]) or total + credits > max_credits:
                continue
            selected.append(course)
            total += credits
            remaining.remove(course)
        planned_earlier.update(course["course_key"] for course in selected)
        plan_terms.append({"term": term, "status": "conditional", "total_credits": total, "courses": selected})

    unresolved = student_records.get("unresolved_requirements", [])
    unscheduled = []
    for course in remaining:
        key = course["course_key"]
        if official.get(key, "") > semesters[-1]:
            reason = f"官方課程表排在{course['curriculum_term']}（{official[key]}），不在這次規劃的學期內。"
        elif (first := earlier_part.get(key)) and first not in planned_earlier:
            reason = f"要先修完{by_rule[first]['title']}，這次規劃的學期排不下。"
        elif not course["eligible_semesters"]:
            reason = "未在可用學期找到精確課名與學分的歷史開課紀錄。"
        else:
            reason = f"{term_count} 學期範圍或每學期學分上限不足。"
        unscheduled.append({**course, "reason": reason})

    warnings = [
        "歷年開課只作為未來候選依據，不保證未來學期開課。",
        "同名同學分只用於找出歷史候選，課程代碼可能不同；不等同學分採認。",
        "必修依 112 課程表的授課學期排入；已錯過的必修補在之後最早的同一個上或下學期，兩門都在候選時，(二) 一定排在 (一) 之後。",
        "除了 (一)(二) 的先後，未取得其他可驗證的先修關係、時段衝突及未來正式課表，排課需再人工核對。",
        "沒有匹配紀錄不代表未修；請先確認本機修課資料完整，尤其 iSTU 清單不含通過狀態。",
    ]
    if student_records.get("status") != "imported":
        warnings.append("目前沒有已匯入修課紀錄，候選清單視為一般規則規劃，尚非個人剩餘課程。")
    elif student_records.get("source") == "iSTU_student_page":
        warnings.append("iSTU 課程清單只確認課名與學分，無法判定已通過或仍在修。")

    warnings.extend(f"{other_credits_text(row)}這次先不重排。" for row in checklist if row.get("taken"))
    if any(item["course_key"].startswith("professional_elective:") for item in pending_confirmation):
        warnings.append("已有專業選修紀錄待確認，暫未把它們算入 10 學分門檻；候選選修可能需要調整。")
    open_titles = {item["title"] for item in checklist if item.get("status") != "reported_passed"
                   and (item.get("title"), item.get("credits")) not in excluded_titles}
    for key, first in earlier_part.items():
        title = by_rule[key]["title"]
        if first is None and title.replace("(二)", "(一)") in open_titles:
            warnings.append(f"已選{title}，但{title.replace('(二)', '(一)')}還沒確認通過，也不在這次候選內；請先確認修課順序。")
    if selected_first and selected_course_ids:
        warnings.append("你選擇先排挑選的課程，所以挑選的必修可能提早，其他必修可能延後，和 112 課程表的學期不同。")
    if selected_course_ids:
        warnings.append("公開課綱所選課程僅是排課候選；未對應規則的課程不計入畢業學分或畢業資格。")

    basis = {
        "rules": rules, "history": history,
        "student": {
            "status": student_records.get("status"), "source": student_records.get("source"),
            "captured_at": student_records.get("captured_at"),
            "summary": student_records.get("summary"),
            "checklist": [{key: row.get(key) for key in ("code", "title", "credits", "category", "status")}
                          for row in checklist],
        },
        "options": {"max_credits": max_credits, "term_count": term_count,
                    "start_term": resolved_start_term,
                    "completed_course_ids": sorted(completed_course_ids)},
    }
    if selected_course_ids is not None:
        basis["options"]["selected_course_ids"] = sorted(selected_course_ids)
        basis["selected_sources"] = [row for row in registry["sources"] if row["course_id"] in selected_course_ids]
    if priority_policy != "required_first":
        basis["options"]["priority_policy"] = priority_policy
    basis_version = sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode("utf-8")).hexdigest()
    result = {
        "status": "conditional_preview",
        "basis_version": basis_version,
        "cohort": rules["entry_academic_year"],
        "start_term": semesters[0],
        "max_credits": max_credits,
        "term_count": term_count,
        "history_terms": history.get("covered_terms", terms),
        "history_source": history["source"],
        "terms": plan_terms,
        "pending_confirmation": pending_confirmation,
        "unscheduled": unscheduled,
        "unresolved_requirements": unresolved,
        "warnings": warnings,
    }
    if selected_course_ids is not None:
        result["selected_course_ids"] = sorted(selected_course_ids)
        if excluded_reasons:
            result["excluded_reasons"] = excluded_reasons
    if priority_policy != "required_first":
        result["priority_policy"] = priority_policy
    result["verification"] = verify_semester_plan(result)
    return result


def verify_semester_plan(plan: dict) -> dict:
    courses = [course for term in plan["terms"] for course in term["courses"]]
    keys = [course["course_key"] for course in courses] + [course["course_key"] for course in plan["unscheduled"]]
    duplicate = len(keys) != len(set(keys))
    over_limit = any(term["total_credits"] != sum(course["credits"] for course in term["courses"])
                     or term["total_credits"] > plan["max_credits"] for term in plan["terms"])
    passed = any(course["record_status"] not in {"no_matching_record", "reported_failed"} for course in courses)
    wrong_season = any(term["term"].split("-")[1] not in course["eligible_semesters"]
                       for term in plan["terms"] for course in term["courses"])
    checks = [
        {"name": "duplicate_courses", "status": "failed" if duplicate else "passed", "message": "候選課程不可重複。"},
        {"name": "credit_limit", "status": "failed" if over_limit else "passed", "message": "每學期學分不得超過上限。"},
        {"name": "already_passed", "status": "failed" if passed else "passed", "message": "已通過或待確認課程不可排入。"},
        {"name": "historical_season", "status": "failed" if wrong_season else "passed", "message": "排入學期須符合歷年開課學期或 112 課程表的授課學期。"},
        {"name": "prerequisite", "status": "unknown", "message": "未取得可驗證的先修關係。"},
        {"name": "timetable", "status": "unknown", "message": "未取得未來正式課表與時段。"},
        {"name": "future_offering", "status": "unknown", "message": "歷史開課不保證未來開課。"},
    ]
    return {"status": "failed" if any(row["status"] == "failed" for row in checks) else "conditional", "checks": checks}


def apply_plan_assignments(preview: dict, assignments: dict) -> dict:
    """Apply only course-to-term moves; all course facts come from the server preview."""
    if not isinstance(assignments, dict):
        raise ValueError("assignments 必須是課程與學期的對照物件。")
    courses = {course["course_key"]: course for term in preview["terms"] for course in term["courses"]}
    courses.update({course["course_key"]: course for course in preview["unscheduled"]})
    terms = {term["term"]: [] for term in preview["terms"]}
    if set(assignments) - set(courses):
        raise ValueError("assignments 包含不屬於候選清單的課程。")
    locations = {course["course_key"]: term["term"] for term in preview["terms"] for course in term["courses"]}
    locations.update({course["course_key"]: None for course in preview["unscheduled"]})
    for key, term in assignments.items():
        if term is not None and (type(term) is not str or term not in terms):
            raise ValueError("assignments 包含無效的規劃學期。")
        if term is not None and term.split("-")[1] not in courses[key]["eligible_semesters"]:
            raise ValueError("所選學期沒有歷年開課或 112 課程表的依據。")
        locations[key] = term
    result = {**preview, "terms": [], "unscheduled": []}
    for key, course in courses.items():
        term = locations[key]
        if term is None:
            result["unscheduled"].append({**course, "reason": "尚未排入規劃學期。"})
        else:
            terms[term].append({field: value for field, value in course.items() if field != "reason"})
    for term in preview["terms"]:
        selected = terms[term["term"]]
        result["terms"].append({**term, "courses": selected,
                                "total_credits": sum(course["credits"] for course in selected)})
    result["verification"] = verify_semester_plan(result)
    if result["verification"]["status"] == "failed":
        raise ValueError("課程安排未通過重複課程、狀態或學分上限核對。")
    return result
