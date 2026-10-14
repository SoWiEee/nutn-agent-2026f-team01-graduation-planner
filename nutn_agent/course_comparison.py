"""Deterministic comparison of indexed public course evidence."""

from __future__ import annotations

import json
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "data"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def compare_courses(course_ids: list[str]) -> dict:
    """Compare two to four distinct indexed offerings in caller-supplied order."""
    if not isinstance(course_ids, (list, tuple)) or not 2 <= len(course_ids) <= 4:
        raise ValueError("course_ids must contain two to four indexed courses")

    sources = {item["course_id"]: item for item in _load(DATA / "source_registry.json")["sources"]}
    if any(not isinstance(course_id, str) or course_id not in sources for course_id in course_ids) or len(set(course_ids)) != len(course_ids):
        raise ValueError("course_ids must be distinct indexed courses")

    chunks = _load(DATA / "corpus.json")["chunks"]
    mappings = {item["course_id"]: item for item in _load(DATA / "planning/course_code_map.json")["courses"]}
    history = _load(DATA / "planning/course_offerings_history.json")
    rules = _load(DATA / "planning/graduation_rules_112.json")
    required = {item["code"]: item for item in rules["required_professional_courses"]["courses"]}
    electives = {item["code"]: item for item in rules["professional_elective_courses"]}
    curriculum_source = rules["sources"]["curriculum"]

    courses = []
    all_aspects = set()
    for course_id in course_ids:
        source = sources[course_id]
        if source["status"] != "active_for_fixture":
            raise ValueError(f"course source is unavailable: {course_id}")
        evidence = [
            {
                "chunk_id": chunk["chunk_id"],
                "source_id": source["source_id"],
                "locator": chunk["locator"],
                "text": chunk["text"],
                "supported_aspects": chunk["supported_aspects"],
            }
            for chunk in chunks
            if chunk["source_id"] == source["source_id"] and chunk["source_version"] == source["term"]
        ]
        covered = {aspect for item in evidence for aspect in item["supported_aspects"]}
        all_aspects.update(covered)

        mapping = mappings.get(course_id, {})
        historical_offerings = [
            {
                "term": item["term"],
                "course_code": item["course_code"],
                "detail_url": item["detail_url"],
                "same_code_as_current": item["course_code"] == source["course_code"],
            }
            for item in history["offerings"]
            if item["title"] == source["course_title"] and item["credits"] == source["credits"]
        ]
        historical_offerings.sort(key=lambda item: (item["term"], item["course_code"]))
        code = mapping.get("curriculum_code")
        rule_course = required.get(code) or electives.get(code)
        verified = (
            rules["entry_academic_year"] == 112
            and rules["status"] == "partial_verified"
            and mapping.get("status") == "exact_title_credit"
            and mapping.get("offering_code") == source["course_code"]
            and mapping.get("term") == source["term"]
            and mapping.get("title") == source["course_title"]
            and rule_course is not None
            and mapping.get("curriculum_title") == rule_course["title_zh"]
            and rule_course["credits"] == source["credits"]
        )
        rule_mapping = {"status": "unresolved", "cohort": 112}
        if verified:
            requirement = "professional_required" if code in required else "professional_elective"
            locator = rules["required_professional_courses"]["locator"] if code in required else rules["credit_requirements"]["professional_elective"]["locator"]
            rule_mapping = {
                "status": "verified",
                "cohort": 112,
                "curriculum_code": code,
                "curriculum_title": rule_course["title_zh"],
                "requirement": requirement,
                "citation": {**curriculum_source, "locator": locator},
            }
        courses.append({
            "course_id": course_id,
            "title": source["course_title"],
            "title_en": source.get("course_title_en", ""),
            "offering_code": source["course_code"],
            "credits": source["credits"],
            "category": source["category"],
            "term": source["term"],
            "rule_mapping": rule_mapping,
            "historical_offerings": historical_offerings,
            "source": {
                "source_id": source["source_id"],
                "title": source["title"],
                "url": source["original_url"],
                "version": source["term"],
            },
            "evidence": evidence,
            "aspect_coverage": covered,
        })

    aspects = sorted(all_aspects)
    for course in courses:
        course["aspect_coverage"] = {aspect: aspect in course["aspect_coverage"] for aspect in aspects}
    return {"courses": courses, "aspects": aspects, "history_source": history["source"],
            "history_terms": history["covered_terms"], "history_basis": "exact title and credit; course codes remain distinct"}
