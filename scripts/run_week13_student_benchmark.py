"""Run four fixed, code-graded Week13 cases with synthetic private storage.

Run: uv run --locked python scripts/run_week13_student_benchmark.py
No Gemini, browser, iSTU, or real student file is read by this baseline.
"""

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
from nutn_agent.benchmark_report import CASE_IDS, REPORT_PATH, validate_report
from nutn_agent.plan_store import PlanStore
from nutn_agent.student_records import store_istu_snapshot, student_records_payload


BASE = "http://127.0.0.1:8765"
HEADERS = {"Origin": BASE, "Sec-Fetch-Site": "same-origin"}
PLAN_ID = "00000000-0000-4000-8000-000000001301"
SOURCE_FILES = (
    "scripts/run_week13_student_benchmark.py", "nutn_agent/benchmark_report.py",
    "nutn_agent/web.py", "nutn_agent/plan_store.py", "nutn_agent/student_records.py",
    "nutn_agent/semester_planner.py", "nutn_agent/orchestration.py", "nutn_agent/retrieval.py",
    "nutn_agent/service.py", "data/corpus.json", "data/source_registry.json",
    "eval/fixed_queries.json",
    "data/planning/graduation_rules_112.json", "data/planning/course_offerings_history.json",
)


def request(client: TestClient, method: str, path: str, **kwargs) -> dict:
    response = client.request(method, path, headers=HEADERS, **kwargs)
    if response.status_code != 200 or response.headers.get("cache-control") != "no-store":
        raise AssertionError(f"{path}: HTTP {response.status_code} or missing no-store")
    return response.json()


def grade(case_id: str, title: str, expected: dict, action) -> dict:
    started = perf_counter()
    try:
        actual, evidence = action()
        status = "PASS" if actual == expected else "FAIL"
    except Exception as exc:
        actual, evidence, status = {"error_type": type(exc).__name__}, {}, "FAIL"
    return {"id": case_id, "title": title, "expected": expected, "actual": actual,
            "status": status, "elapsed_ms": round((perf_counter() - started) * 1000, 2),
            "evidence": evidence}


def run_cases() -> list[dict]:
    with TemporaryDirectory(prefix="nutn-week13-benchmark-") as directory:
        private = Path(directory) / "private"
        istu_file = private / "istu_records.json"
        normalized_file = private / "student_records.json"
        plan_file = private / "semester_plans.json"
        store_istu_snapshot([{"term": "115-1", "title": "資料結構", "credits": 3}], storage=istu_file)

        def synthetic_records() -> dict:
            return student_records_payload(storage=istu_file, normalized_storage=normalized_file)

        with patch.object(web, "student_records_payload", synthetic_records), patch.object(
            web, "PlanStore", lambda: PlanStore(storage=plan_file)
        ), TestClient(web.app, base_url=BASE, client=("127.0.0.1", 50130)) as client:
            def graphics():
                answer = request(client, "POST", "/api/ask", json={
                    "question": "計算機圖學的課綱列了哪些主題與期末成果？",
                    "course_id": "computer-graphics", "mode": "offline", "executor": "manual",
                })
                retrieval = answer.get("retrieval") or {}
                citations = retrieval.get("citations") or []
                selected = set(retrieval.get("selected_context") or [])
                cited = {item["chunk_id"] for item in citations}
                actual = {"status": answer.get("status"),
                          "citation_scope": "selected_context" if cited and cited <= selected else "invalid",
                          "model_requests": answer.get("orchestration", {}).get("model_requests")}
                return actual, {"course_id": "computer-graphics", "cited_chunk_ids": sorted(cited),
                                "source_ids": sorted({item["source_id"] for item in citations})}

            def unsupported():
                answer = request(client, "POST", "/api/ask", json={
                    "question": "期末專題一定要用 Unity 做 3D 遊戲嗎？",
                    "course_id": "computer-graphics", "mode": "offline", "executor": "manual",
                })
                actual = {"status": answer.get("status"), "answer_present": answer.get("answer") is not None,
                          "missing_aspects": answer.get("retrieval", {}).get("missing_aspects"),
                          "model_requests": answer.get("orchestration", {}).get("model_requests")}
                return actual, {"course_id": "computer-graphics", "source_scope": "public_syllabus_only"}

            selected_course_ids = ["computer-graphics", "data-mining"]
            options = {"max_credits": 12, "term_count": 2, "start_term": "116-1",
                       "completed_course_ids": [], "selected_course_ids": selected_course_ids}
            preview = None

            def preview_case():
                nonlocal preview
                preview = request(client, "POST", "/api/semester-plan", json={
                    key: value for key, value in options.items() if key != "completed_course_ids"
                })
                listed = request(client, "GET", "/api/semester-plans")
                actual = {"status": preview.get("status"),
                          "verification": preview.get("verification", {}).get("status"),
                          "saved_plan_count": len(listed.get("plans", [])), "file_exists": plan_file.exists(),
                          "selection_carried": set(preview.get("selected_course_ids", [])) ==
                          set(selected_course_ids)}
                selected = set(preview.get("selected_course_ids", []))
                return actual, {"selected_course_ids": sorted(selected),
                                "basis_version": preview.get("basis_version"),
                                "pending_status_count": synthetic_records()["summary"]["pending_status_count"]}

            def save_case():
                if preview is None:
                    raise AssertionError("preview unavailable")
                saved = request(client, "POST", "/api/semester-plans", json={
                    "id": PLAN_ID, "title": "Week13 合成候選計畫", "learning_goal": "比較公開課綱",
                    "options": options, "basis_version": preview["basis_version"], "assignments": {},
                })
                loaded = request(client, "GET", f"/api/semester-plans/{PLAN_ID}")
                listed = request(client, "GET", "/api/semester-plans")
                actual = {"revision": saved.get("revision"),
                          "readback_matches": bool(saved.get("snapshot")) and
                          loaded.get("snapshot") == saved.get("snapshot") and loaded.get("id") == PLAN_ID,
                          "saved_plan_count": len(listed.get("plans", [])),
                          "file_exists": plan_file.exists()}
                return actual, {"synthetic_plan_id": PLAN_ID, "file_exists": plan_file.exists(),
                                "stale": loaded.get("stale")}

            cases = [
                grade(CASE_IDS[0], "圖學課綱有據回答", {"status": "answered",
                      "citation_scope": "selected_context", "model_requests": 0}, graphics),
                grade(CASE_IDS[1], "缺乏專題指定形式的證據", {"status": "insufficient_evidence",
                      "answer_present": False, "missing_aspects": ["project_format"],
                      "model_requests": 0}, unsupported),
                grade(CASE_IDS[2], "合成候選預覽不寫入", {"status": "conditional_preview",
                      "verification": "conditional", "saved_plan_count": 0,
                      "file_exists": False, "selection_carried": True}, preview_case),
                grade(CASE_IDS[3], "明確保存合成計畫後讀回", {"revision": 1,
                      "readback_matches": True, "saved_plan_count": 1,
                      "file_exists": True}, save_case),
            ]
            return cases


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORT_PATH)
    args = parser.parse_args()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", *SOURCE_FILES],
                                    cwd=ROOT, text=True).strip()
    cases = run_cases()
    report = validate_report({
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_commit": commit, "source_state": "working_tree" if dirty else "committed",
        "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in SOURCE_FILES},
        "mode": "deterministic_in_process", "live_status": "LIVE_NOT_RUN",
        "passed": sum(case["status"] == "PASS" for case in cases), "total": len(cases), "cases": cases,
    })
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{report['total']} code-graded PASS; LIVE_NOT_RUN; {output}")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
