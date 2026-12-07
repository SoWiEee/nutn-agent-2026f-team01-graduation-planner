"""Compare the existing single advisor with the central team on fixed synthetic tasks.

Only model request counts, result categories, course/source IDs, hashes, and timing
are saved. Student records, saved preferences, prompts, and raw answers are not.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent import advisor_chat, central_agent, generation
from nutn_agent.advisor_chat import AdvisorChat


CASES: tuple[dict[str, Any], ...] = (
    {
        "id": "uncertain_direction",
        "message": "我還不確定自己想學什麼，想先釐清學習方向，暫時不要推薦課程或保存資料。",
        "expected_intent": "explore",
        "expected_course_id": None,
    },
    {
        "id": "graphics_courses",
        "message": "我對 3D 圖學有興趣，想找能學 OpenGL 的課程。請在方向探索提供有課綱依據的選項，不要保存資料。",
        "expected_intent": "courses",
        "expected_course_id": "computer-graphics",
    },
    {
        "id": "ambiguous_route",
        "message": "我不知道該先對照還缺什麼，還是找下一步能學的東西，你能幫我先釐清嗎？",
        "expected_intent": "explore",
        "expected_course_id": None,
        "expected_route_status": "needs_clarification",
    },
)
SOURCE_PATHS = (
    "scripts/compare_agent_team.py",
    "nutn_agent/central_agent.py",
    "nutn_agent/agent_routing.py",
    "nutn_agent/advisor_chat.py",
    "nutn_agent/course_recommendation.py",
    "data/corpus.json",
    "data/source_registry.json",
    "skills/nutn-study-advisor/SKILL.md",
    "skills/nutn-study-advisor/references/exploration.md",
    "skills/nutn-study-advisor/references/learning-choices.md",
)


def digest(value: str | bytes) -> str:
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def source_ids(matches: list[dict], source_by_course_term: dict[tuple[str, str], str]) -> list[str]:
    return sorted({source_by_course_term[(item["course_id"], item["term"])]
                   for item in matches if (item.get("course_id"), item.get("term")) in source_by_course_term})


def run_arm(case: dict, arm: str, source_by_course_term: dict[tuple[str, str], str]) -> dict:
    calls = 0
    token_counts: dict[str, int] = {}
    factory = generation._create_agent_platform_client

    class CountedClient:
        def __init__(self, project: str, location: str, *, timeout_ms: int = 30000):
            self.client = factory(project, location, timeout_ms=timeout_ms)
            self.models = self

        def generate_content(self, **kwargs):
            nonlocal calls
            calls += 1
            response = self.client.models.generate_content(**kwargs)
            usage = getattr(response, "usage_metadata", None)
            for name in ("prompt_token_count", "candidates_token_count", "total_token_count"):
                count = getattr(usage, name, None)
                if type(count) is int:
                    token_counts[name] = token_counts.get(name, 0) + count
            return response

        def close(self):
            self.client.close()

    advisor = AdvisorChat(memory_reader=lambda: {"interests": [], "interest": None})
    row = {"arm": arm, "live_status": "LIVE_NOT_RUN", "input_sha256": digest(case["message"]),
           "synthetic_empty_approved_interests": True, "private_student_files_read": False}
    started = perf_counter()
    with patch.object(advisor_chat, "_create_agent_platform_client", CountedClient), \
            patch.object(central_agent, "_create_agent_platform_client", CountedClient):
        try:
            if arm == "single_advisor":
                result = advisor.reply(case["message"])
                matches = result.get("matches", {}).get("matches", [])
                model_requests = result.get("matches", {}).get("model_requests", 0)
                course_ids = [item["course_id"] for item in matches]
                checks = {
                    "advisor_answered": result.get("status") == "answered" and bool(result.get("answer")),
                    "expected_intent": result.get("intent") == case["expected_intent"],
                    "expected_courses": (case["expected_course_id"] in course_ids
                                         if case["expected_course_id"] else not course_ids),
                    "request_count_matches_sdk": model_requests == calls,
                }
                row.update(advisor_status=result.get("status"), intent=result.get("intent"),
                           fallback_reason=result.get("fallback_reason"),
                           answer_sha256=digest(result["answer"]) if result.get("answer") else None,
                           answer_char_count=len(result.get("answer", "")),
                           course_ids=course_ids,
                           source_ids=source_ids(matches, source_by_course_term),
                           reported_model_requests=model_requests, checks=checks)
            else:
                result = central_agent.coordinate(case["message"], gemini_enabled=True, advisor=advisor)
                matches = result.get("matches", [])
                course_ids = [item["course_id"] for item in matches]
                route = result["route"]
                model_requests = result["trace"]["model_requests"]
                if case.get("expected_route_status") == "needs_clarification":
                    choices = route.get("choices", [])
                    checks = {
                        "clarification_handoff": result.get("status") == "handoff"
                        and route.get("status") == "needs_clarification",
                        "bounded_choices": 2 <= len(choices) <= 4
                        and all(choice.get("intent") in central_agent.BRANCHES for choice in choices),
                        "no_specialist_execution": [item["agent_id"] for item in result["assignments"]]
                        == ["central_coordinator"],
                        "gemini_coordinator": route.get("trace", {}).get("source") == "gemini_router",
                        "request_count_matches_sdk": model_requests == calls,
                        "no_private_data_read": not result["trace"]["approved_interests_read"]
                        and not result["trace"]["student_records_read"]
                        and not result["trace"]["saved_plans_read"],
                    }
                else:
                    checks = {
                        "integrated": result.get("status") == "integrated" and bool(result.get("answer")),
                        "advisor_route": route.get("status") == "routed"
                        and route.get("choice", {}).get("intent") == "interest_exploration",
                        "gemini_coordinator": route.get("trace", {}).get("source") == "gemini_router",
                        "expected_intent": result.get("intent") == case["expected_intent"],
                        "expected_courses": (case["expected_course_id"] in course_ids
                                             if case["expected_course_id"] else not course_ids),
                        "deterministic_evidence_worker": any(
                            item["agent_id"] == "course_evidence" and item["model_requests"] == 0
                            for item in result["assignments"]),
                        "request_count_matches_sdk": model_requests == calls,
                        "no_student_records_or_plans": not result["trace"]["student_records_read"]
                        and not result["trace"]["saved_plans_read"],
                    }
                row.update(team_status=result.get("status"), intent=result.get("intent"),
                           route_status=route.get("status"),
                           route_intent=route.get("choice", {}).get("intent"),
                           coordinator_source=route.get("trace", {}).get("source"),
                           routing_diagnostic=route.get("trace", {}).get("routing_diagnostic"),
                           answer_sha256=digest(result["answer"]) if result.get("answer") else None,
                           answer_char_count=len(result.get("answer", "")),
                           course_ids=course_ids,
                           source_ids=source_ids(matches, source_by_course_term),
                           assignments=[{key: item.get(key) for key in (
                               "agent_id", "status", "model_requests", "elapsed_ms", "source", "source_ids")
                               if key in item} for item in result["assignments"]],
                           reported_model_requests=model_requests, checks=checks)
            row["live_status"] = ("LIVE_NOT_RUN" if calls == 0 else
                                  "LIVE_PASS" if all(checks.values()) else "LIVE_FAIL")
        except Exception as error:
            row.update(error_type=type(error).__name__,
                       live_status="LIVE_FAIL" if calls else "LIVE_NOT_RUN")
    row["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    row["sdk_generate_requests"] = calls
    row["observed_token_counts"] = token_counts or None
    return row


def save(output: Path, report: dict) -> None:
    report["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/week08-agent-comparison.json")
    parser.add_argument("--case", action="append", choices=[case["id"] for case in CASES])
    parser.add_argument("--arm", action="append", choices=["single_advisor", "central_team"])
    args = parser.parse_args()
    selected_cases = [case for case in CASES if not args.case or case["id"] in args.case]
    selected_arms = [arm for arm in ("single_advisor", "central_team") if not args.arm or arm in args.arm]
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    source_by_course_term = {(item["course_id"], item["term"]): item["source_id"]
                             for item in registry["sources"]
                             if item.get("status") == "active_for_fixture"}
    case_rows: list[dict[str, Any]] = [
        {"case_id": case["id"], "input_sha256": digest(case["message"]),
         "expected_intent": case["expected_intent"],
         "expected_course_id": case["expected_course_id"],
         "arms": {arm: {"live_status": "LIVE_NOT_RUN"}
                  for arm in ("single_advisor", "central_team")}}
        for case in selected_cases
    ]
    report: dict[str, Any] = {
        "schema_version": 1,
        "scope": ("Real configured ADC/Gemini. Fixed synthetic one-turn inputs; fresh advisor per arm; "
                  "empty synthetic approved interests; same checked-in public catalog. "
                  "Single is one LLM advisor with a verifier; Multi adds an LLM coordinator and "
                  "a deterministic public-syllabus worker, not three LLM agents. "
                  "No student records, saved plans, real preferences, raw answers, or prompts in artifact. "
                  "Provider configuration may be read from local .env for ADC; its values are never saved."),
        "comparison_limits": ("Small fixed synthetic sample, one run per selected arm, sequential Single-first order; "
                              "the SDK uses each workflow's existing generation settings with no explicit seed. "
                              "Latency and answer differences cannot establish general quality or speed superiority."),
        "selected_case_ids": [case["id"] for case in selected_cases],
        "selected_arms": selected_arms,
        "source_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                        capture_output=True, text=True, check=True).stdout.strip(),
        "source_sha256": {path: digest((ROOT / path).read_bytes()) for path in SOURCE_PATHS},
        "model": generation._load_setting("GEMINI_MODEL", generation.DEFAULT_GEMINI_MODEL),
        "cases": case_rows,
    }
    save(output, report)
    for case, case_row in zip(selected_cases, case_rows):
        for arm in selected_arms:
            case_row["arms"][arm] = run_arm(case, arm, source_by_course_term)
            save(output, report)
            print(f"{case['id']} {arm}: {case_row['arms'][arm]['live_status']}", flush=True)
        single = case_row["arms"]["single_advisor"]
        team = case_row["arms"]["central_team"]
        if "elapsed_ms" in single and "elapsed_ms" in team:
            case_row["comparison"] = {
                "same_input_and_public_data": True,
                "shared_course_ids": sorted(set(single.get("course_ids", [])) & set(team.get("course_ids", []))),
                "elapsed_ms_difference_multi_minus_single": round(team["elapsed_ms"] - single["elapsed_ms"], 2),
                "sdk_request_difference_multi_minus_single": team["sdk_generate_requests"] - single["sdk_generate_requests"],
                "quality_claim": "not_established_by_small_synthetic_sample",
            }
        else:
            case_row["comparison"] = {"status": "LIVE_NOT_RUN", "reason": "one_arm_not_selected"}
        save(output, report)
    statuses = [case["arms"][arm]["live_status"] for case in case_rows for arm in selected_arms]
    report["live_status"] = ("LIVE_FAIL" if "LIVE_FAIL" in statuses else
                             "LIVE_PASS" if statuses and all(status == "LIVE_PASS" for status in statuses)
                             else "LIVE_NOT_RUN")
    save(output, report)
    print(json.dumps({"output": str(output), "live_status": report["live_status"],
                      "statuses": statuses}, ensure_ascii=False), flush=True)
    return 1 if report["live_status"] == "LIVE_FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
