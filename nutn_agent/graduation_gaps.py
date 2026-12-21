"""Actionable, conditional 112-cohort gaps from local reported records."""

from __future__ import annotations


KNOWN = ("professional_required", "professional_elective", "college_core", "general_education_core",
         "general_education_elective", "free_elective")
OPTIONAL = {"general_education_elective", "free_elective"}


def gaps_payload(records: dict, entry_year: int = 112) -> dict:
    if type(entry_year) is not int or not 100 <= entry_year <= 199:
        raise ValueError("Invalid entry year.")
    if entry_year != 112:
        return {"status": "unsupported_cohort", "categories": [], "unresolved": [],
                "next_action": "目前僅有 112 入學年度的規則，請先核對適用入學年度與官方畢業門檻。"}
    progress = records.get("progress", {})
    checklist = records.get("requirement_checklist", [])
    categories = []
    for category in KNOWN:
        if category not in progress and category in OPTIONAL:
            continue
        totals = progress.get(category, {})
        required = totals.get("required_credits", 0)
        passed = totals.get("completed_credits", 0)
        # Electives are a menu: once their credits are met, untaken ones are not gaps.
        optional = category == "professional_elective" and passed >= required
        categories.append({
            "category": category,
            "required_credits": required,
            "reported_passed_credits": passed,
            "remaining_credits": max(0, required - passed),
            "to_free_elective": totals.get("to_free_elective", 0),
            "items": [
                {"title": row["title"], "credits": row["credits"], "status": row["status"], "code": row["code"]}
                for row in checklist if row["category"] == category and row["status"] != "reported_passed"
                and not (optional and row["status"] == "no_matching_record")
            ],
        })
    unresolved = list(records.get("unresolved_requirements", []))
    mapped_unknown = sum(row.get("record_status") == "unknown" and row.get("curriculum_match") is not None
                         for row in records.get("records", []))
    unmapped = sum(row.get("curriculum_match") is None for row in records.get("records", []))
    failed = sum(row.get("record_status") == "failed" for row in records.get("records", []))
    if mapped_unknown:
        unresolved.append({"category": "unknown_status", "status": "awaiting_confirmation",
                           "reason": f"{mapped_unknown} 筆課程狀態未確認，不能計入通過學分。"})
    if unmapped:
        unresolved.append({"category": "unmapped_records", "status": "needs_official_course_mapping",
                           "reason": f"{unmapped} 筆課程無法對應具名要求，請人工核對課程採計。"})
    if failed:
        unresolved.append({"category": "reported_failed", "status": "needs_retake_or_confirmation",
                           "reason": f"{failed} 筆課程由使用者標示未通過，請核對重修或其他採計方式。"})
    if records.get("status") != "imported":
        next_action = "先匯入或確認本機修課紀錄，再檢視 112 入學年度的條件式缺口。"
    elif mapped_unknown:
        next_action = "先確認課程的通過狀態；未知狀態不能計入通過學分。"
    elif unmapped:
        next_action = "核對無法對應的課程與官方採計規則。"
    elif failed:
        next_action = "核對未通過課程的重修與採計方式。"
    else:
        next_action = "依官方成績與畢業審核資料確認剩餘要求。"
    return {"status": "ready", "categories": categories, "unresolved": unresolved,
            "next_action": next_action}


LABELS = {"professional_required": "專業必修", "professional_elective": "專業選修",
          "college_core": "院核心", "general_education_core": "通識核心",
          "general_education_elective": "通識領域選修", "free_elective": "自由選修"}


def graduation_answer(gaps: dict) -> str:
    """One chat reply computed on this machine; the records never reach a model."""
    if gaps["status"] != "ready":
        return gaps["next_action"]
    short = [c for c in gaps["categories"] if c["remaining_credits"]]
    met = [LABELS[c["category"]] for c in gaps["categories"] if not c["remaining_credits"]]
    if not short:
        head = "依本機已回報通過的紀錄，已整理的門檻都已達到。"
    else:
        parts = "、".join(
            f"{LABELS[c['category']]}還差 {c['remaining_credits']} 學分"
            f"（{c['reported_passed_credits']} / {c['required_credits']}）" for c in short)
        head = (f"依本機已回報通過的紀錄，{parts}，這幾類共還差 "
                f"{sum(c['remaining_credits'] for c in short)} 學分。")
        ongoing = [i["title"] for c in short for i in c["items"] if i["status"] == "in_progress"]
        if ongoing:
            head += "本學期修課中：" + "、".join(ongoing) + "，通過後會計入。"
        if met:
            head += "、".join(met) + "已達門檻。"
    notes = [item["reason"] for item in gaps["unresolved"] if item.get("reason")]
    tail = "".join(notes[:2])
    return head + tail + "正式資格以學校畢業審核為準。"
