"""Record one synthetic, in-process HTTP student workflow without touching user data."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent import web
from nutn_agent.plan_store import PlanStore
from nutn_agent.student_records import store_istu_snapshot, student_records_payload


BASE = "http://127.0.0.1:8765"
HEADERS = {"Origin": BASE, "Sec-Fetch-Site": "same-origin"}
PLAN_ID = "00000000-0000-4000-8000-000000001201"
QUESTION = "計算機圖學的課綱列了哪些主題與期末成果？"
OUTPUT = ROOT / "artifacts/week12-student-workflow-record.json"
SOURCE_FILES = (
    "scripts/record_week12_student_flow.py",
    "nutn_agent/web.py",
    "nutn_agent/student_records.py",
    "nutn_agent/graduation_gaps.py",
    "nutn_agent/course_comparison.py",
    "nutn_agent/semester_planner.py",
    "nutn_agent/plan_store.py",
    "nutn_agent/service.py",
    "nutn_agent/retrieval.py",
    "nutn_agent/tool_use.py",
    "nutn_agent/orchestration.py",
    "nutn_agent/generation.py",
    "data/corpus.json",
    "data/source_registry.json",
    "eval/fixed_queries.json",
    "data/planning/graduation_rules_112.json",
    "data/planning/course_offerings_history.json",
    "data/planning/course_code_map.json",
)


def require(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def request(client: TestClient, method: str, path: str, **kwargs) -> tuple[dict, float]:
    started = perf_counter()
    response = client.request(method, path, headers=HEADERS, **kwargs)
    elapsed_ms = round((perf_counter() - started) * 1000, 2)
    require(response.status_code == 200, f"{path}: unexpected HTTP {response.status_code}")
    require(response.headers.get("cache-control") == "no-store", f"{path}: missing no-store")
    return response.json(), elapsed_ms


def run_flow(steps: list[dict]) -> None:
    with TemporaryDirectory(prefix="nutn-week12-") as directory:
        private = Path(directory) / "private"
        istu_file = private / "istu_records.json"
        normalized_file = private / "student_records.json"
        plan_file = private / "semester_plans.json"
        # This is a synthetic row with no identity, grade or real student's record.
        store_istu_snapshot(
            [{"term": "115-1", "title": "資料結構", "credits": 3}], storage=istu_file
        )

        def synthetic_records() -> dict:
            return student_records_payload(storage=istu_file, normalized_storage=normalized_file)

        with patch.object(web, "student_records_payload", synthetic_records), patch.object(
            web, "PlanStore", lambda: PlanStore(storage=plan_file)
        ), TestClient(web.app, base_url=BASE, client=("127.0.0.1", 50120)) as client:
            records, elapsed = request(client, "GET", "/api/student-records")
            require(records["status"] == "imported", "synthetic record was not imported")
            require(records["summary"]["record_count"] == 1, "record count changed")
            require(records["summary"]["pending_status_count"] == 1, "unknown status was lost")
            steps.append({"step": "read_synthetic_record", "status": "PASS", "elapsed_ms": elapsed,
                          "record_count": 1, "pending_status_count": 1,
                          "storage": records["storage"]})

            gaps, elapsed = request(client, "GET", "/api/graduation-gaps?entry_year=112")
            require(gaps["status"] == "ready", "112-cohort gap summary unavailable")
            require(any(item["category"] == "unknown_status" for item in gaps["unresolved"]),
                    "unknown record was counted as completed")
            steps.append({"step": "check_graduation_progress", "status": "PASS",
                          "elapsed_ms": elapsed, "gap_status": gaps["status"],
                          "unresolved_categories": sorted({item["category"] for item in gaps["unresolved"]})})

            answer, elapsed = request(client, "POST", "/api/ask", json={
                "question": QUESTION, "course_id": "computer-graphics", "mode": "offline",
                "executor": "manual",
            })
            retrieval = answer.get("retrieval") or {}
            citations = retrieval.get("citations") or []
            selected = set(retrieval.get("selected_context") or [])
            require(answer["status"] == "answered" and bool(citations), "public course question failed")
            require({item["chunk_id"] for item in citations} <= selected,
                    "answer cited evidence outside selected context")
            require(answer["orchestration"]["model_requests"] == 0,
                    "offline question unexpectedly called a model")
            steps.append({"step": "ask_public_syllabus", "status": "PASS", "elapsed_ms": elapsed,
                          "answer_status": answer["status"],
                          "selected_chunk_ids": sorted(selected),
                          "cited_chunk_ids": sorted({item["chunk_id"] for item in citations}),
                          "source_ids": sorted({item["source_id"] for item in citations}),
                          "model_requests": 0})

            comparison, elapsed = request(client, "POST", "/api/course-comparison", json={
                "course_ids": ["computer-graphics", "data-mining"]
            })
            courses = comparison["courses"]
            require({course["course_id"] for course in courses} ==
                    {"computer-graphics", "data-mining"}, "comparison omitted a chosen course")
            require(all(course["evidence"] and course["source"]["source_id"] for course in courses),
                    "comparison lacks public evidence")
            steps.append({"step": "compare_public_courses", "status": "PASS", "elapsed_ms": elapsed,
                          "course_ids": sorted(course["course_id"] for course in courses),
                          "source_ids": sorted(course["source"]["source_id"] for course in courses)})

            options = {"max_credits": 12, "term_count": 2, "start_term": "116-1",
                       "completed_course_ids": [],
                       "selected_course_ids": ["computer-graphics", "data-mining"]}
            preview, elapsed = request(client, "POST", "/api/semester-plan", json={
                key: value for key, value in options.items() if key != "completed_course_ids"
            })
            require(preview["status"] == "conditional_preview", "plan was presented as final")
            require(preview["basis_version"], "plan lacks a versioned basis")
            require(preview["verification"]["status"] == "conditional", "plan verification missing")
            require(preview["selected_course_ids"] == sorted(options["selected_course_ids"]),
                    "compared course selection was not carried into plan")
            candidates = [course for term in preview["terms"] for course in term["courses"]]
            candidates.extend(preview["unscheduled"])
            require({"計算機圖學", "資料探勘"} <= {course["title"] for course in candidates},
                    "selected courses vanished from both scheduled and unscheduled candidates")
            steps.append({"step": "preview_candidate_plan", "status": "PASS", "elapsed_ms": elapsed,
                          "plan_status": preview["status"], "verification": "conditional",
                          "basis_version": preview["basis_version"],
                          "selected_course_ids": options["selected_course_ids"],
                          "selected_course_outcomes": {
                              title: "scheduled" if any(
                                  course["title"] == title for term in preview["terms"]
                                  for course in term["courses"]
                              ) else "unscheduled" for title in ("計算機圖學", "資料探勘")
                          },
                          "selected_course_unplaced_reasons": {
                              course["title"]: course["reason"] for course in preview["unscheduled"]
                              if course["title"] in {"計算機圖學", "資料探勘"}
                          },
                          "scheduled_course_count": sum(len(term["courses"]) for term in preview["terms"])})

            before, elapsed = request(client, "GET", "/api/semester-plans")
            require(before["plans"] == [] and not plan_file.exists(),
                    "preview wrote a plan without an explicit save")
            steps.append({"step": "confirm_no_automatic_save", "status": "PASS",
                          "elapsed_ms": elapsed, "saved_plan_count": 0})

            save_payload = {"id": PLAN_ID, "title": "Week12 合成學習計畫",
                            "learning_goal": "比較圖學與資料探勘後再安排候選課程",
                            "options": options, "basis_version": preview["basis_version"],
                            "assignments": {}}
            saved, elapsed = request(client, "POST", "/api/semester-plans", json=save_payload)
            require(saved["id"] == PLAN_ID and saved["revision"] == 1 and plan_file.exists(),
                    "explicit save did not persist version one")
            require(saved["learning_goal"] == save_payload["learning_goal"],
                    "learning goal was not saved with plan")
            steps.append({"step": "explicit_save", "status": "PASS", "elapsed_ms": elapsed,
                          "saved_revision": saved["revision"], "snapshot_status": saved["snapshot"]["status"]})

            loaded, elapsed = request(client, "GET", f"/api/semester-plans/{PLAN_ID}")
            listed, _ = request(client, "GET", "/api/semester-plans")
            require(loaded["snapshot"] == saved["snapshot"] and loaded["revision"] == 1,
                    "saved snapshot did not survive readback")
            require([row["id"] for row in listed["plans"]] == [PLAN_ID],
                    "saved plan missing from list")
            steps.append({"step": "reload_saved_plan", "status": "PASS", "elapsed_ms": elapsed,
                          "saved_revision": loaded["revision"], "stale": loaded["stale"],
                          "saved_plan_count": len(listed["plans"])})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "test_kind": "synthetic_in_process_http",
        "live_status": "LIVE_NOT_RUN",
        "offline_status": "FAIL",
        "scope": "One fixed 112-cohort synthetic record; public catalog; local TestClient; temporary private storage; offline answer. No real student data, Gemini, iSTU or browser.",
        "source_commit_before_record": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in SOURCE_FILES},
        "steps": [],
    }
    try:
        run_flow(report["steps"])
        report["offline_status"] = "PASS"
    except Exception as error:
        report["failure"] = {"error_type": type(error).__name__,
                             "check": str(error) if isinstance(error, AssertionError) else "workflow_exception"}
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['offline_status']}: {len(report['steps'])} steps; {output}")
    return 0 if report["offline_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
