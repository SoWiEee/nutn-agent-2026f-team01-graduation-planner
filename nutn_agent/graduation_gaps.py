"""Actionable, conditional 112-cohort gaps from local reported records."""

from __future__ import annotations

import re

from .course_facts import next_chance_text, required_courses
from .semester_planner import other_credits_text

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
                {"title": row["title"], "credits": row["credits"], "status": row["status"], "code": row["code"],
                 **({"taken": row["taken"]} if row.get("taken") else {})}
                for row in checklist if row["category"] == category and row["status"] != "reported_passed"
                and not (optional and row["status"] == "no_matching_record")
            ],
        })
    unresolved = list(records.get("unresolved_requirements", []))
    mapped_unknown = sum(row.get("record_status") == "unknown" and row.get("curriculum_match") is not None
                         for row in records.get("records", []))
    retitled = [row for row in checklist if row.get("taken")]
    explained = {row["code"] for row in retitled}
    unmapped = sum(row.get("curriculum_match") is None and not (
        row.get("record_status") != "failed"
        and explained & {course["code"] for course in row.get("credit_mismatch_candidates", [])})
        for row in records.get("records", []))
    failed = sum(row.get("record_status") == "failed" for row in records.get("records", []))
    if retitled:
        # First, so the chat answer mentions it too.
        unresolved.insert(0, {"category": "other_credits", "status": "awaiting_confirmation",
                              "reason": "".join(map(other_credits_text, retitled)) + "確認前先不計入學分。"})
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
    elif retitled:
        next_action = f"先問系辦「{'」「'.join(row['title'] for row in retitled)}」能否採計。"
    elif unmapped:
        next_action = "核對無法對應的課程與官方採計規則。"
    elif failed:
        next_action = "核對未通過課程的重修與採計方式。"
    else:
        next_action = "依官方成績與畢業審核資料確認剩餘要求。"
    passed_titles = {row.get("title") for row in records.get("records", []) if row.get("record_status") == "passed"}
    failed_titles = list(dict.fromkeys(
        row["title"] for row in records.get("records", [])
        if row.get("record_status") == "failed" and row.get("title") and row["title"] not in passed_titles))
    return {"status": "ready", "categories": categories, "unresolved": unresolved,
            "next_action": next_action, "imported": records.get("status") == "imported",
            "record_count": len(records.get("records", [])), "failed_titles": failed_titles}


LABELS = {"professional_required": "專業必修", "professional_elective": "專業選修",
          "college_core": "院核心", "general_education_core": "通識核心",
          "general_education_elective": "通識領域選修", "free_elective": "自由選修"}


TOTAL_CREDITS = 132
_WORRY = re.compile(r"壓力|焦慮|擔心|害怕|好怕|我(?:很|好)?怕|睡不|崩潰|好累|慌|完蛋|來不及|stress|worried", re.IGNORECASE)
_HOW = re.compile(r"怎麼算|如何算|算出來|確定|準嗎|準確|可信|根據什麼|依據|how.{0,20}calculat", re.IGNORECASE)
# A worry the credit figures answer first; asked again, the student wants the next step instead.
ASKS_ENOUGH = re.compile(r"延畢|畢不了業|(?:學分|畢業).{0,8}(?:不(?:太)?夠|來不及|夠不夠)|(?:能不能|可不可以|會不會).{0,4}畢業")
_DELAY = re.compile(r"延畢|來得及|來不及|畢得了|畢不了|準時畢業|(?:能|可)(?:不能|不可以|以)?.{0,4}畢業|on time", re.IGNORECASE)
_TRANSFER = re.compile(r"抵免|轉學|轉系|外校|transfer", re.IGNORECASE)
_COHORT = re.compile(r"(?<!\d)(1\d\d)\s*(?:學年度?|年度?|級)?\s*(?:入學|進來|新生|的學生)|(?:入學|新生|我是)\D{0,4}(1\d\d)(?!\d|-|\s*學分)")


def _retakes(titles: list[str]) -> str:
    """Name the failed courses; a required one also gets its next possible term."""
    required = required_courses()
    must = [f"「{title}」（下次通常在 {next_chance_text(required[title])}）" for title in titles if title in required]
    other = [f"「{title}」" for title in titles if title not in required]
    text = ""
    if must:
        text += "標示未通過、需要重修的必修有" + "、".join(must) + "。"
    if other:
        text += "、".join(other) + "也標示未通過，如果不是必修，可以改修其他課補學分。"
    return text


def _without_records(cohort: str) -> str:
    needs = "、".join(f"{label} {credits} 學分" for label, credits in (
        ("專業必修", 71), ("專業選修", 10), ("院核心", 4), ("通識", 28), ("自由選修", 20)))
    return ("你還沒有匯入修課紀錄，所以我算不出你差多少。"
            f"以 112 入學的規則，畢業至少要 {TOTAL_CREDITS} 學分：{needs}。{cohort}"
            "想看自己的進度，到「畢業進度」匯入修課紀錄就能對照。")


def graduation_answer(gaps: dict, question: str = "") -> str:
    """One chat reply computed on this machine; the records never reach a model."""
    if gaps["status"] != "ready":
        return gaps["next_action"]
    year = _COHORT.search(question)
    cohort = next((value for value in year.groups() if value), "") if year else ""
    other_cohort = (f"你說你是 {cohort} 入學，我只整理了 112 入學的規則，數字只能參考，請以系上 {cohort} 的課程表為準。"
                    if cohort and cohort != "112" else "")
    transfer = ("抵免由系上和教務處認定，我這裡沒有收錄抵免規則，請先向系辦確認哪些課能抵。" if _TRANSFER.search(question) else "")
    if not gaps.get("imported", True):
        return transfer + _without_records(other_cohort)
    short = [c for c in gaps["categories"] if c["remaining_credits"]]
    met = [LABELS[c["category"]] for c in gaps["categories"] if not c["remaining_credits"]]
    missing = sum(c["remaining_credits"] for c in short)
    retakes = _retakes(gaps.get("failed_titles", []))
    comfort = "會擔心很正常，我們一項一項看。" if _WORRY.search(question) else ""
    support = ("如果睡不好或壓力持續一陣子，也可以找學校諮商單位或導師聊聊。" if comfort else "")
    official = "正式資格以學校畢業審核為準。"

    if transfer:
        return (transfer + (f"目前依你匯入的紀錄，已整理的類別還差 {missing} 學分，沒有把未認定的抵免算進去。" if short else "")
                + other_cohort + official)
    if _HOW.search(question):
        return (f"我把你匯入的 {gaps.get('record_count', 0)} 筆紀錄，逐筆對照 112 入學的課程表：只有標示通過、課名和學分都對得上的課才計入；"
                "修課中、未通過、狀態不明或對不上的課都先不算。"
                + (f"這樣算下來還差 {missing} 學分。" if short else "這樣算下來，已整理的門檻都達到了。")
                + "所以紀錄有漏或標錯，結果就會不準，可以在「畢業進度」逐筆核對。" + other_cohort + official)
    if _DELAY.search(question) and short:
        light, full = -(-missing // 20), -(-missing // 15)
        terms = f"{light} 個學期" if light == full else f"{light} 到 {full} 個學期"
        domain = "" if any(c["category"] == "general_education_elective" for c in gaps["categories"]) else (
            "通識領域選修要另外核對，不在這個數字裡。")
        return (comfort + f"已整理的類別還差 {missing} 學分，一學期修 15 到 20 學分的話，大約要 {terms}。"
                + domain + retakes + "必修多半一年只開一次，會不會延畢要看這些課排不排得進去；可以跟我說「幫我排修課計畫」，直接看每學期的安排。"
                + support + other_cohort + official)
    if not short:
        head = "依本機已回報通過的紀錄，已整理的門檻都已達到。"
    else:
        parts = "、".join(
            f"{LABELS[c['category']]}還差 {c['remaining_credits']} 學分"
            f"（{c['reported_passed_credits']} / {c['required_credits']}）" for c in short)
        head = f"依本機已回報通過的紀錄，{parts}，這幾類共還差 {missing} 學分。"
        ongoing = [i["title"] for c in short for i in c["items"] if i["status"] == "in_progress"]
        if ongoing:
            head += "本學期修課中：" + "、".join(ongoing) + "，通過後會計入。"
        if met:
            head += "、".join(met) + "已達門檻。"
    notes = [item["reason"] for item in gaps["unresolved"]
             if item.get("reason") and not (retakes and item.get("category") == "reported_failed")]
    return comfort + head + retakes + "".join(notes[:2]) + support + other_cohort + official
