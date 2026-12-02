"""Read-only A/B analysis of validated saved snapshots, never fresh previews."""

from __future__ import annotations

from math import fsum, sqrt

from .plan_store import _assignments, _basis_version, _id, _options, _snapshot, _title


def comparison_ids(payload: object) -> tuple[str, str]:
    if not isinstance(payload, dict) or set(payload) != {"plan_a_id", "plan_b_id"}:
        raise ValueError("比較須提供 plan_a_id 與 plan_b_id，且不接受其他欄位。")
    return _id(payload["plan_a_id"]), _id(payload["plan_b_id"])


def _validate(plan: object) -> None:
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
        # The store's validator checks duplicates, course facts, totals, terms,
        # verification and agreement with the already-applied assignments.
        _snapshot(plan)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise ValueError("已保存計畫的快照或安排無效，無法比較；未修改原計畫。") from None


def _courses(plan: dict) -> dict:
    snapshot = plan["snapshot"]
    courses = {
        course["course_key"]: {**course, "term": term["term"]}
        for term in snapshot["terms"] for course in term["courses"]
    }
    courses.update({course["course_key"]: {**course, "term": None} for course in snapshot["unscheduled"]})
    return courses


def _statistics(plan: dict) -> dict:
    terms = [{"term": row["term"], "credits": row["total_credits"]} for row in plan["snapshot"]["terms"]]
    credits = [row["credits"] for row in terms]
    total = fsum(credits)
    mean = total / len(credits)
    return {
        "id": plan["id"], "title": plan["title"], "revision": plan["revision"],
        "basis_version": plan["basis_version"], "stale": plan["stale"],
        "start_term": plan["snapshot"]["start_term"], "term_count": len(terms),
        "max_credits": plan["snapshot"]["max_credits"], "terms": terms,
        "total_credits": total, "average_credits": mean,
        "maximum_credits": max(credits), "minimum_credits": min(credits),
        "population_stddev": sqrt(fsum((value - mean) ** 2 for value in credits) / len(credits)),
        "unscheduled_count": len(plan["snapshot"]["unscheduled"]),
    }


def compare_saved_plans(plan_a: dict, plan_b: dict) -> dict:
    """Compare original snapshots in O(C log C + T log T), without mutating inputs."""
    _validate(plan_a)
    _validate(plan_b)
    a, b = _statistics(plan_a), _statistics(plan_b)
    warnings = []
    for field, code, message in (
        ("basis_version", "basis_mismatch", "兩份計畫的規劃依據版本不同；版本亦包含規劃選項，不一定表示校方資料變動。"),
        ("start_term", "start_mismatch", "開始學期不同；負擔圖按實際學期對齊，不把第幾學期視為相同學期。"),
        ("term_count", "length_mismatch", "規劃學期數不同；平均與標準差各以原規劃範圍計算，不補零，也不直接據此排序。"),
        ("max_credits", "limit_mismatch", "每學期學分上限不同，請連同原規劃條件解讀。"),
    ):
        if a[field] != b[field]:
            warnings.append({"code": code, "message": message})
    for label, plan in (("A", a), ("B", b)):
        if plan["stale"]:
            warnings.append({"code": f"stale_{label.lower()}", "message": f"計畫 {label} 的規劃依據需要重新核對，不代表整份計畫錯誤；仍比較原保存內容。"})

    courses_a, courses_b = _courses(plan_a), _courses(plan_b)
    rows = []
    for key in sorted(courses_a.keys() | courses_b.keys()):
        ca, cb = courses_a.get(key), courses_b.get(key)
        ta, tb = ca["term"] if ca else None, cb["term"] if cb else None
        if ca is None:
            kind = "only_b"
        elif cb is None:
            kind = "only_a"
        elif ta == tb:
            kind = "unchanged"
        elif ta is None:
            kind = "scheduled"
        elif tb is None:
            kind = "unscheduled"
        else:
            kind = "moved"
        course = ca if ca is not None else cb
        assert course is not None  # key comes from the union of both course maps
        metadata_changed = bool(ca and cb and (ca["title"] != cb["title"] or ca["credits"] != cb["credits"]))
        rows.append({
            "course_key": key, "title": course["title"],
            "credits": None if ca and cb and ca["credits"] != cb["credits"] else course["credits"],
            "title_a": ca["title"] if ca else None, "title_b": cb["title"] if cb else None,
            "credits_a": ca["credits"] if ca else None, "credits_b": cb["credits"] if cb else None,
            "present_a": ca is not None, "present_b": cb is not None,
            "term_a": ta, "term_b": tb, "type": kind, "metadata_changed": metadata_changed,
        })
    if any(row["metadata_changed"] for row in rows):
        warnings.append({"code": "course_metadata_mismatch", "message": "相同 course_key 的課名或學分不同；已分別保留兩份快照的數值，請核對來源版本。"})
    terms_a = {row["term"]: row["credits"] for row in a["terms"]}
    terms_b = {row["term"]: row["credits"] for row in b["terms"]}
    return {
        "plan_a": a, "plan_b": b,
        "same_horizon": a["start_term"] == b["start_term"] and a["term_count"] == b["term_count"],
        "warnings": warnings,
        "term_comparison": [{"term": term, "credits_a": terms_a.get(term), "credits_b": terms_b.get(term)}
                            for term in sorted(terms_a.keys() | terms_b.keys())],
        "courses": rows,
        "difference_count": sum(1 for row in rows if row["type"] != "unchanged" or row["metadata_changed"]),
        "notice": "學分分布不等於課程難度、學習效果或正式開課可行性；本比較不判定哪份較好，也不是畢業資格認定。",
    }
