"""Conditional multi-semester candidates grounded in local rules and public history."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TERM = re.compile(r"[0-9]{3}-[12]\Z")


def _next_term(term: str) -> str:
    year, semester = (int(value) for value in term.split("-"))
    return f"{year}-2" if semester == 1 else f"{year + 1}-1"


def build_semester_plan(
    student_records: dict,
    *,
    max_credits: int = 15,
    term_count: int = 6,
    start_term: str | None = None,
    history: dict | None = None,
) -> dict:
    if type(max_credits) is not int or not 3 <= max_credits <= 24:
        raise ValueError("max_credits 請填 3 至 24 的整數。")
    if type(term_count) is not int or not 1 <= term_count <= 8:
        raise ValueError("term_count 請填 1 至 8 的整數。")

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
    semesters = []
    for _ in range(term_count):
        semesters.append(start_term)
        start_term = _next_term(start_term)

    checklist = student_records.get("requirement_checklist", [])
    offerings_by_title_credits = {}
    for row in offerings:
        offerings_by_title_credits.setdefault((row["title"], row["credits"]), []).append(row)
    eligible = [item for item in checklist if item.get("category") in {
        "professional_required", "college_core", "general_education_core"
    } and item.get("status") in {"no_matching_record", "reported_failed"}]
    pending_confirmation = [
        {"code": item.get("code"), "title": item["title"], "category": item["category"], "status": item["status"]}
        for item in checklist if item.get("status") in {"in_progress", "awaiting_confirmation"}
    ]

    elective_rule = rules["credit_requirements"]["professional_elective"]
    elective_progress = student_records.get("progress", {}).get("professional_elective", {})
    elective_need = max(0, elective_rule["minimum_credits"] - elective_progress.get("completed_credits", 0))
    electives = [item for item in checklist if item.get("category") == "professional_elective"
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

    by_rule = {}
    for item in eligible:
        observed = offerings_by_title_credits.get((item["title"], item["credits"]), [])
        by_rule.setdefault(item.get("code") or f"{item['category']}:{item['title']}", {
            "code": item.get("code"), "title": item["title"], "credits": item["credits"],
            "category": item["category"], "basis": "exact_title_and_credits",
            "record_status": item["status"], "offerings": observed,
            "eligible_semesters": sorted({row["term"].split("-")[1] for row in observed}),
        })

    remaining = list(by_rule.values())
    plan_terms = []
    for term in semesters:
        semester_number = term.split("-")[1]
        selected = []
        total = 0
        for course in remaining[:]:
            if semester_number not in course["eligible_semesters"] or total + course["credits"] > max_credits:
                continue
            selected.append(course)
            total += course["credits"]
            remaining.remove(course)
        plan_terms.append({"term": term, "status": "conditional", "total_credits": total, "courses": selected})

    unresolved = student_records.get("unresolved_requirements", [])
    unscheduled = []
    for course in remaining:
        reason = "未在可用學期找到精確課名與學分的歷史開課紀錄。" if not course["offerings"] else f"{term_count} 學期範圍或每學期學分上限不足。"
        unscheduled.append({**course, "reason": reason})

    warnings = [
        "歷年開課只作為未來候選依據，不保證未來學期開課。",
        "同名同學分只用於找出歷史候選，課程代碼可能不同；不等同學分採認。",
        "未取得可驗證的先修關係、時段衝突及未來正式課表，排課需再人工核對。",
        "沒有匹配紀錄不代表未修；請先確認本機修課資料完整，尤其 iSTU 清單不含通過狀態。",
    ]
    if student_records.get("status") != "imported":
        warnings.append("目前沒有已匯入修課紀錄，候選清單視為一般規則規劃，尚非個人剩餘課程。")
    elif student_records.get("source") == "iSTU_student_page":
        warnings.append("iSTU 課程清單只確認課名與學分，無法判定已通過或仍在修。")

    if any(item["category"] == "professional_elective" for item in pending_confirmation):
        warnings.append("已有專業選修紀錄待確認，暫未把它們算入 10 學分門檻；候選選修可能需要調整。")

    return {
        "status": "conditional_preview",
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
