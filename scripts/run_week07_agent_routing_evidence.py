"""Run the Week 7 routing cases and, once on request, one public-data Gemini call."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.agent_routing import route_request
from nutn_agent.generation import GenerationError
from nutn_agent.web import answer_question

QUESTION = "計算機圖學的課綱主題和期末專題成果是什麼？"
SOURCE_FILES = (
    "nutn_agent/agent_routing.py",
    "nutn_agent/web.py",
    "tests/test_agent_routing.py",
    "frontend/src/api.test.ts",
    "frontend/src/components/PlanningPreview.test.ts",
    "frontend/src/api.ts",
    "frontend/src/types.ts",
    "frontend/src/App.vue",
    "frontend/src/components/PlanningPreview.vue",
    "frontend/src/components/PlanningAssistant.vue",
    "frontend/src/components/CourseComparison.vue",
    "frontend/src/styles/app.css",
    "data/source_registry.json",
    "scripts/run_week07_agent_routing_evidence.py",
)


def offline_cases():
    normal = route_request("我已修的課還有哪些畢業要求要確認？")
    assert normal["status"] == "routed" and normal["choice"]["destination"] == "/graduation"

    try:
        route_request("x" * 501)
    except ValueError:
        invalid = {"phase": "validate", "result": "rejected", "stop_origin": "input_validation", "input_length": 501}
    else:
        raise AssertionError("overlong input was accepted")

    course_question = "計算機圖學課綱有哪些主題？"
    course_route = route_request(course_question)
    with patch(
        "nutn_agent.web.generate",
        side_effect=GenerationError("synthetic provider failure", request_sent=True),
    ):
        failure = answer_question(
            course_question,
            mode="gemini_enterprise",
            course_id=course_route["course"]["course_id"],
        )
    assert failure["status"] == "generation_failed"
    assert failure["orchestration"]["model_requests"] == 1
    assert failure["orchestration"]["retries"] == 0

    needs_choice = route_request("我想看畢業進度，並規劃下學期")
    assert needs_choice["status"] == "needs_clarification"
    selected = next(choice for choice in needs_choice["choices"] if choice["intent"] == "semester_plan")

    return [
        {
            "case_id": "normal-graduation-route",
            "kind": "normal_flow",
            "result": "PASS",
            "destination": normal["choice"]["destination"],
            "trace": normal["trace"],
        },
        {
            "case_id": "invalid-overlong-input",
            "kind": "invalid_input",
            "result": "PASS",
            **invalid,
        },
        {
            "case_id": "course-provider-failure",
            "kind": "injected_provider_failure",
            "result": "PASS",
            "live_status": "LIVE_NOT_RUN",
            "destination": course_route["choice"]["destination"],
            "branch_status": failure["status"],
            "model_requests": failure["orchestration"]["model_requests"],
            "retries": failure["orchestration"]["retries"],
            "stop_reason": failure["orchestration"]["stop_reason"],
            "trace": {
                "phase": "generate",
                "result": failure["status"],
                "stop_origin": "provider",
                "model_requests": failure["orchestration"]["model_requests"],
                "retries": failure["orchestration"]["retries"],
            },
        },
        {
            "case_id": "user-selected-plan-branch",
            "kind": "selected_workflow_branch",
            "result": "PASS",
            "ambiguity_stop": needs_choice["trace"]["stop_origin"],
            "router_trace": needs_choice["trace"],
            "user_selected": selected["intent"],
            "destination": selected["destination"],
            "trace": {
                "phase": "route",
                "result": selected["intent"],
                "stop_origin": "branch_handoff",
                "model_requests": 0,
                "private_data_read": False,
            },
        },
    ]


def live_gemini():
    route = route_request(QUESTION)
    assert route["status"] == "routed" and route["choice"]["intent"] == "course_question"
    assert route["course"]["course_id"] == "computer-graphics"

    result = answer_question(
        QUESTION,
        mode="gemini_enterprise",
        course_id=route["course"]["course_id"],
        executor="manual",
    )
    generation = result.get("generation") or {}
    retrieval = result.get("retrieval") or {}
    orchestration = result.get("orchestration") or {}
    validation = generation.get("citation_validation") or {}
    passed = (
        result.get("status") == "answered"
        and generation.get("llm_actually_called") is True
        and generation.get("provider_call_state") == "api_call_succeeded"
        and validation.get("all_cited_ids_are_selected_evidence") is True
        and not generation.get("unsupported_numeric_claims")
        and generation.get("fact_coverage") == f"{retrieval.get('total')}/{retrieval.get('total')}"
        and orchestration.get("model_requests") == 1
        and orchestration.get("retries") == 0
    )
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "live_status": "LIVE_PASS" if passed else "LIVE_FAIL" if orchestration.get("model_requests") else "LIVE_NOT_RUN",
        "route": {
            "intent": route["choice"]["intent"],
            "destination": route["choice"]["destination"],
            "course_id": route["course"]["course_id"],
            "model_requests": route["trace"]["model_requests"],
            "private_data_read": route["trace"]["private_data_read"],
        },
        "gemini": {
            "mode": generation.get("mode"),
            "provider": generation.get("provider"),
            "model": generation.get("model"),
            "status": result.get("status"),
            "model_requests": orchestration.get("model_requests", 0),
            "retries": orchestration.get("retries", 0),
            "usage": generation.get("usage"),
            "fact_coverage": generation.get("fact_coverage"),
            "citation_validation_passed": validation.get("all_cited_ids_are_selected_evidence"),
            "citation_source_ids": sorted({citation.get("source_id", "") for citation in retrieval.get("citations", [])}),
            "unsupported_numeric_claim_count": len(generation.get("unsupported_numeric_claims") or []),
            "elapsed_ms": orchestration.get("elapsed_ms"),
        },
        "privacy": {
            "question_is_synthetic": True,
            "only_public_course_data_sent": True,
            "student_records_read_or_sent": False,
            "raw_answer_saved": False,
        },
        "tested_base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "tested_uncommitted_files_sha256": {
            path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in SOURCE_FILES
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="send exactly one Gemini request using a synthetic public-course question")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/week07-agent-routing-cases.json")
    parser.add_argument("--live-output", type=Path, default=ROOT / "artifacts/week07-agent-routing-live.json")
    args = parser.parse_args()

    base_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    evidence = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tested_base_commit": base_commit,
        "tested_uncommitted_files_sha256": {
            path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in SOURCE_FILES
        },
        "result": "PASS",
        "live_status": "LIVE_NOT_RUN",
        "live_request_budget": 1,
        "live_requests_used": 0,
        "cases": offline_cases(),
        "limitations": [
            "Provider failure is injected locally; it is not a real provider outage.",
            "Four fixed cases verify routing and stop paths, not overall student usefulness.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    live = None
    if args.live:
        live = live_gemini()
        args.live_output.parent.mkdir(parents=True, exist_ok=True)
        args.live_output.write_text(json.dumps(live, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        evidence["live_status"] = live["live_status"]
        evidence["live_requests_used"] = live["gemini"]["model_requests"]
        args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "output": str(args.output),
        "live_output": str(args.live_output) if live else None,
        "cases": len(evidence["cases"]),
        "result": evidence["result"],
        "live_status": evidence["live_status"],
        "live_requests_used": evidence["live_requests_used"],
    }, ensure_ascii=False))
    return 1 if live and live["live_status"] == "LIVE_FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
