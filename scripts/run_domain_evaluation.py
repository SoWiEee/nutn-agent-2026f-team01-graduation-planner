"""Evaluate public queries and synthetic planning; --live adds four query runs (up to 12 SDK requests)."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.course_comparison import compare_courses
from nutn_agent.planning_workflow import planning_workflow
from nutn_agent.semester_planner import build_semester_plan
from nutn_agent.service import run_query
from nutn_agent.student_records import _map_records
from nutn_agent.web import answer_question, load_data

SOURCE_FILES = (
    "scripts/run_domain_evaluation.py", "tests/test_domain_evaluation.py", "tests/test_planning_data.py",
    "tests/test_grounding.py", "tests/test_plan_store.py", "tests/test_planning_workflow.py",
    "tests/test_semester_planner.py",
    "eval/domain_queries.json", "eval/fixed_queries.json",
    "nutn_agent/service.py", "nutn_agent/retrieval.py", "nutn_agent/web.py",
    "nutn_agent/orchestration.py", "nutn_agent/generation.py", "nutn_agent/course_comparison.py",
    "nutn_agent/planning_workflow.py", "nutn_agent/semester_planner.py", "nutn_agent/plan_store.py",
    "nutn_agent/student_records.py", "data/corpus.json", "data/source_registry.json",
    "data/planning/evaluation_cases.json", "data/planning/course_offerings_history.json",
    "data/planning/official_data_status.json", "data/planning/graduation_rules_112.json",
)
LIVE_REQUEST_BUDGET = 12


def _read(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _summary(response: dict) -> dict:
    retrieval = response.get("retrieval") or {}
    generation = response.get("generation") or {}
    orchestration = response["orchestration"]
    citations = retrieval.get("citations") or []
    selected = retrieval.get("selected_context") or []
    total = retrieval.get("total")
    grounded = (
        response["status"] == "answered"
        and bool(citations)
        and {item["chunk_id"] for item in citations} <= set(selected)
        and generation.get("fact_coverage") == f"{total}/{total}"
        and not generation.get("unsupported_numeric_claims")
    )
    if generation.get("mode") == "gemini_enterprise":
        grounded = grounded and generation.get("provider_call_state") == "api_call_succeeded" and (
            generation.get("citation_validation") or {}
        ).get("all_cited_ids_are_selected_evidence") is True
    return {
        "status": response["status"], "grounded_status": "source_backed" if grounded else "not_grounded",
        "selected_chunk_ids": selected, "citation_chunk_ids": [item["chunk_id"] for item in citations],
        "missing_aspects": retrieval.get("missing_aspects"),
        "run_id": orchestration["run_id"], "executor": orchestration["executor"],
        "elapsed_ms": orchestration["elapsed_ms"], "model_requests": orchestration["model_requests"],
        "retries": orchestration["retries"], "provider_call_state": generation.get("provider_call_state"),
        "input_tokens": (generation.get("usage") or {}).get("input_tokens"),
        "output_tokens": (generation.get("usage") or {}).get("output_tokens"),
        "fact_coverage": generation.get("fact_coverage"),
        "answer_completion": generation.get("answer_completion"),
        "unsupported_numeric_claims": generation.get("unsupported_numeric_claims"),
        "reason": response.get("reason"),
    }


def _passes(case: dict, response: dict, summary: dict) -> bool:
    if case["should_abstain"]:
        return response["status"] in {"unsupported", "insufficient_evidence"} and response["answer"] is None and summary["model_requests"] == 0
    return summary["grounded_status"] == "source_backed" and response["status"] == "answered"


def evaluate_queries(cases: list[dict], corpus: dict, registry: dict, *, live: bool) -> tuple[list[dict], list[dict], int]:
    offline = []
    for case in cases:
        gold = set(case["acceptable_chunk_ids"])
        baseline = run_query(case, corpus, registry, top_k=3)
        initial = baseline["trace"]["attempts"][0]["candidate_chunk_ids"]
        baseline_chunks = {chunk["chunk_id"]: chunk for chunk in corpus["chunks"]}
        covered = {aspect for chunk_id in initial for aspect in baseline_chunks[chunk_id]["supported_aspects"]}
        runs = []
        for executor in ("manual", "langgraph"):
            response = answer_question(case["query"], course_id=case["course_id"], executor=executor)
            summary = _summary(response)
            summary["expectation_passed"] = _passes(case, response, summary) and summary["model_requests"] == 0
            runs.append(summary)
        offline.append({
            "case_id": case["case_id"], "course_id": case["course_id"],
            "should_abstain": case["should_abstain"],
            "baseline": {
                "method": "initial_ranked_evidence_only", "initial_top_k": 3,
                "initial_candidate_chunk_ids": initial,
                "gold_recall_at_3": round(len(gold.intersection(initial)) / len(gold), 3) if gold else None,
                "required_aspects_covered_at_3": len(covered.intersection(case["required_aspects"])),
                "required_aspects_total": len(case["required_aspects"]),
                "expanded_retrieval_used": len(baseline["trace"]["attempts"]) > 1,
            },
            "runs": runs, "passed": all(run["expectation_passed"] for run in runs),
        })

    live_runs = []
    used = 0
    if live:
        selected = []
        for case in cases:
            if not case["should_abstain"] and all(case["course_id"] != item["course_id"] for item in selected):
                selected.append(case)
            if len(selected) == 2:
                break
        if len(selected) != 2:
            raise ValueError("At least two answerable public queries are required for live evaluation")
        for case in selected:
            for executor in ("manual", "langgraph"):
                if used >= LIVE_REQUEST_BUDGET:
                    break
                response = answer_question(case["query"], mode="gemini_enterprise", course_id=case["course_id"], executor=executor)
                summary = _summary(response)
                used += summary["model_requests"]
                summary.update(case_id=case["case_id"], expectation_passed=_passes(case, response, summary))
                live_runs.append(summary)
    return offline, live_runs, used


def evaluate_domain() -> list[dict]:
    checks = []

    comparison = compare_courses(["computer-graphics", "data-mining"])
    ids = {course["source"]["source_id"] for course in comparison["courses"]}
    checks.append({"case_id": "course-comparison", "passed": ids == {"nutn-csie-cg-1151", "nutn-csie-dm-1151"} and all(
        course["evidence"] and all(item["source_id"] == course["source"]["source_id"] for item in course["evidence"])
        for course in comparison["courses"]
    ), "source_ids": sorted(ids)})

    unsupported = planning_workflow({"question": "113學年度入學的畢業規則", "executor": "manual"})
    checks.append({"case_id": "missing-graduation-rules", "passed": unsupported["status"] == "unsupported" and unsupported["result"] is None,
                   "status": unsupported["status"], "model_requests": unsupported["orchestration"]["model_requests"]})

    row = {"term": "115-1", "course_code": "159007", "title": "資料結構", "credits": 3, "status": "unknown"}
    mapped, details = _map_records([row], has_status=True)
    pending = next(item for item in details["requirement_checklist"] if item["title"] == "資料結構")
    checks.append({"case_id": "unknown-record-status", "passed": mapped[0]["record_status"] == "unknown"
                   and pending["status"] == "awaiting_confirmation"
                   and details["progress"]["professional_required"]["completed_credits"] == 0,
                   "record_status": mapped[0]["record_status"], "requirement_status": pending["status"]})

    synthetic = {"status": "synthetic", **details}
    plan = build_semester_plan(synthetic, max_credits=6, term_count=2)
    course_keys = [course.get("code") or course["title"] for term in plan["terms"] for course in term["courses"]]
    checks.append({"case_id": "generated-plan-duplicates-and-load", "passed": plan["status"] == "conditional_preview"
                   and len(course_keys) == len(set(course_keys))
                   and all(term["total_credits"] <= 6 for term in plan["terms"])
                   and any("不保證未來學期開課" in warning for warning in plan["warnings"]),
                   "term_credits": [term["total_credits"] for term in plan["terms"]], "scheduled_count": len(course_keys)})

    history = _read("data/planning/course_offerings_history.json")
    official = _read("data/planning/official_data_status.json")
    checks.append({"case_id": "missing-offering-evidence", "passed": len(history["offerings"]) == 219
                   and history["covered_terms"] == official["offering_history"]["covered_terms"]
                   and official["planned_term_offerings"]["status"] == "missing"
                   and "116-1" not in history["covered_terms"],
                   "historical_rows": len(history["offerings"]), "future_term_status": official["planned_term_offerings"]["status"]})
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Run two public questions with both executors (four query runs; up to 12 SDK requests)")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/domain-evaluation.json")
    args = parser.parse_args()

    corpus, registry, _ = load_data()
    query_fixture = _read("eval/domain_queries.json")
    cases = query_fixture["queries"]
    required = {"case_id", "course_id", "query", "required_aspects", "acceptable_chunk_ids", "should_abstain"}
    if len(cases) < 8 or len({case["case_id"] for case in cases}) != len(cases) or any(not required <= case.keys() for case in cases):
        raise ValueError("Domain query fixture is incomplete")
    offline, live_runs, used = evaluate_queries(cases, corpus, registry, live=args.live)
    domain = evaluate_domain()
    passed = all(item["passed"] for item in offline + domain) and (not args.live or len(live_runs) == 4 and all(item["expectation_passed"] for item in live_runs))
    evidence = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tested_base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "dirty_worktree": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)),
        "source_sha256": {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in SOURCE_FILES},
        "query_fixture": query_fixture["evaluation_id"], "run_modes": ["offline"] + (["gemini_enterprise"] if args.live else []),
        "model_request_budget": LIVE_REQUEST_BUDGET, "model_requests_used": used, "automatic_retries": 0,
        "live_status": "LIVE_NOT_RUN" if not args.live else "LIVE_PASS" if len(live_runs) == 4 and all(item["expectation_passed"] for item in live_runs) else "LIVE_FAIL",
        "offline_queries": offline, "domain_checks": domain, "live_queries": live_runs,
        "saved_plan_tests": {"status": "NOT_RUN_HERE", "verification": "Run unittest test_plan_store separately; no persistent writes in this evaluator"},
        "passed": passed,
        "limitations": ["Ranked gold Recall@3 and aspect coverage are retrieval diagnostics, not complete user benefit.",
                        "Source-backed checks validate selected evidence and numeric claims, not every natural-language claim.",
                        "Synthetic planning checks never read student records; live questions use public syllabus data only."],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "passed": passed, "offline_cases": len(offline),
                      "live_status": evidence["live_status"], "model_requests_used": used}, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
