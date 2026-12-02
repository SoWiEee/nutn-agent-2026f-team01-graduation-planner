"""Compare the current Gemini coordinator prompt with two synthetic few-shot examples."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent import central_agent, generation


CASES: tuple[dict[str, Any], ...] = (
    {"id": "mixed_graphics_graduation",
     "message": "我想看計算機圖學的課綱主題，也想知道這門課能不能算進我的畢業進度。",
     "status": "needs_clarification", "choices": ["course_question", "graduation_progress"]},
    {"id": "graphics_question", "message": "計算機圖學課綱有哪些主題與期末成果？",
     "status": "routed", "intent": "course_question"},
    {"id": "course_comparison", "message": "比較計算機圖學與影像處理的課綱主題。",
     "status": "routed", "intent": "course_compare"},
    {"id": "graduation_progress", "message": "我已修的課還缺哪些畢業要求？",
     "status": "routed", "intent": "graduation_progress"},
    {"id": "semester_plan", "message": "幫我建立下學期候選修課計畫。",
     "status": "routed", "intent": "semester_plan"},
    {"id": "vague_next_step", "message": "我不知道下一步該從哪裡開始，可以先幫我釐清嗎？",
     "status": "needs_clarification"},
)
ARMS = (("baseline", False), ("few_shot_two_examples", True))
OUTPUT = ROOT / "artifacts/week11-router-prompt-comparison.json"


def digest(value: str | bytes) -> str:
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def grade_route(case: dict, route: dict | None) -> dict[str, bool]:
    if route is None:
        return {"model_route": False, "expected_status": False, "expected_choice": False}
    choices = route.get("choices", [])
    expected = case.get("choices")
    if case["status"] == "needs_clarification":
        choice_ids = [choice.get("intent") for choice in choices if isinstance(choice, dict)]
        choice_ok = (set(choice_ids) == set(expected) and len(choice_ids) == len(expected)
                     if expected else 2 <= len(choice_ids) <= 4
                     and len(choice_ids) == len(set(choice_ids))
                     and all(choice in central_agent.BRANCHES for choice in choice_ids))
        choice_ok = choice_ok and bool(route.get("message", "").strip())
    else:
        choice_ok = (route.get("choice") or {}).get("intent") == case["intent"]
    return {
        "model_route": (route.get("trace") or {}).get("source") == "gemini_router"
        and (route.get("trace") or {}).get("private_data_read") is False,
        "expected_status": route.get("status") == case["status"],
        "expected_choice": choice_ok,
    }


def run_arm(case: dict, arm: str, few_shot: bool) -> dict:
    attempts = 0
    provider_responses = 0
    usage = {"prompt_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    usage_responses = 0
    factory = generation._create_agent_platform_client

    class CountedClient:
        def __init__(self, project: str, location: str, *, timeout_ms: int = 30000):
            self.client = factory(project, location, timeout_ms=timeout_ms)
            self.models = self

        def generate_content(self, **kwargs):
            nonlocal attempts, provider_responses, usage_responses
            attempts += 1
            response = self.client.models.generate_content(**kwargs)
            provider_responses += 1
            metadata = getattr(response, "usage_metadata", None)
            if metadata is not None:
                usage_responses += 1
                for key, field in (("prompt_tokens", "prompt_token_count"),
                                   ("output_tokens", "candidates_token_count"),
                                   ("total_tokens", "total_token_count")):
                    count = getattr(metadata, field, None)
                    if type(count) is int:
                        usage[key] += count
            return response

        def close(self):
            self.client.close()

    row = {"arm": arm, "live_status": "LIVE_NOT_RUN", "sdk_attempts": 0,
           "prompt_sha256": digest(central_agent._route_instruction(few_shot)),
           "prompt_chars": len(central_agent._route_instruction(few_shot))}
    started = perf_counter()
    try:
        with patch.object(central_agent, "_create_agent_platform_client", CountedClient):
            route, reported_attempts, diagnostic = central_agent._gemini_route(
                case["message"], "", few_shot=few_shot)
        checks = grade_route(case, route)
        checks["attempt_count_matches_sdk"] = reported_attempts == attempts
        row.update(
            live_status="LIVE_NOT_RUN" if attempts == 0 else
            "LIVE_PASS" if all(checks.values()) else "LIVE_FAIL",
            route_status=route.get("status") if route else None,
            intent=(route.get("choice") or {}).get("intent") if route else None,
            choice_ids=[choice["intent"] for choice in route.get("choices", [])] if route else [],
            clarification_question=route.get("message") if route and
            route.get("status") == "needs_clarification" else None,
            diagnostic=diagnostic,
            reported_model_requests=reported_attempts,
            checks=checks,
        )
    except Exception as error:
        row.update(live_status="LIVE_FAIL" if attempts else "LIVE_NOT_RUN",
                   error_type=type(error).__name__)
    row.update(elapsed_ms=round((perf_counter() - started) * 1000, 2),
               sdk_attempts=attempts, usage=usage if usage_responses else None,
               provider_responses=provider_responses, usage_reported_responses=usage_responses)
    return row


def save(report: dict, output: Path) -> None:
    report["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    output = args.output.resolve()
    case_rows: list[dict[str, Any]] = [
        {"id": case["id"], "input_sha256": digest(case["message"]),
         "expected_status": case["status"], "expected_intent": case.get("intent"),
         "expected_choices": case.get("choices"),
         "arms": {arm: {"live_status": "LIVE_NOT_RUN"} for arm, _ in ARMS}}
        for case in CASES
    ]
    report: dict[str, Any] = {
        "schema_version": 1,
        "scope": "Direct Gemini central router only; same fixed synthetic requests, empty previous context, model, schema and disabled tools. No advisor, student records, plans, real preferences or private prompts are used.",
        "method": "Six held-out cases, one sequential baseline-then-two-example call per case. No seed is configured. SDK attempts include bounded transient retry; usage counts cover only responses with provider metadata. No price estimate.",
        "adoption_rule_set_before_run": "Adopt few-shot only if it passes more exact cases than baseline, regresses none that baseline passed, and every arm obtains a live provider response. Keep baseline on tie or incomplete evidence.",
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": {path: digest((ROOT / path).read_bytes()) for path in (
            "nutn_agent/central_agent.py", "nutn_agent/agent_routing.py",
            "scripts/compare_week11_router_prompts.py", "tests/test_central_agent.py")},
        "model": generation._load_setting("GEMINI_MODEL", generation.DEFAULT_GEMINI_MODEL),
        "prompt_variants": {arm: {"sha256": digest(central_agent._route_instruction(few_shot)),
                                  "chars": len(central_agent._route_instruction(few_shot))}
                            for arm, few_shot in ARMS},
        "cases": case_rows,
        "live_status": "LIVE_NOT_RUN",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    save(report, output)
    for case, case_row in zip(CASES, case_rows):
        for arm, few_shot in ARMS:
            case_row["arms"][arm] = run_arm(case, arm, few_shot)
            save(report, output)
            print(f"{case['id']} {arm}: {case_row['arms'][arm]['live_status']}", flush=True)
    baseline_pass = sum(row["arms"]["baseline"]["live_status"] == "LIVE_PASS"
                        for row in case_rows)
    candidate_pass = sum(row["arms"]["few_shot_two_examples"]["live_status"] == "LIVE_PASS"
                         for row in case_rows)
    regressions = [row["id"] for row in case_rows
                   if row["arms"]["baseline"]["live_status"] == "LIVE_PASS"
                   and row["arms"]["few_shot_two_examples"]["live_status"] != "LIVE_PASS"]
    complete = all(arm["sdk_attempts"] > 0 and arm.get("provider_responses", 0) > 0
                   for row in case_rows for arm in row["arms"].values())
    report["summary"] = {"baseline_pass": baseline_pass, "few_shot_pass": candidate_pass,
                         "regressions": regressions, "all_provider_responses_observed": complete,
                         "adopt_candidate": complete and candidate_pass > baseline_pass and not regressions}
    report["live_status"] = ("LIVE_NOT_RUN" if not any(
        arm.get("sdk_attempts", 0) for row in case_rows for arm in row["arms"].values())
        else "LIVE_PASS" if all(arm["live_status"] == "LIVE_PASS"
                                for row in case_rows for arm in row["arms"].values())
        else "LIVE_FAIL")
    save(report, output)
    print(json.dumps({"output": str(output), "summary": report["summary"],
                      "live_status": report["live_status"]}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
