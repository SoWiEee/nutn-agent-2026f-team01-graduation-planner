"""Run the Week 13 course cases through the production Gemini HTTP path."""

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from nutn_agent.generation import DEFAULT_GEMINI_MODEL, _load_setting
from nutn_agent.web import app
from scripts.run_week13_student_benchmark import BASE, SOURCE_FILES, request

OUTPUT = Path("artifacts/week13-gemini-benchmark.json")
CASES = {
    "graphics_grounded": "計算機圖學的課綱列了哪些主題與期末成果？",
    "unsupported_project_format": "期末專題一定要用 Unity 做 3D 遊戲嗎？",
}


def run_attempt(client: TestClient, case_id: str, question: str) -> dict:
    started = perf_counter()
    try:
        result = request(client, "POST", "/api/ask", json={
            "question": question, "course_id": "computer-graphics",
            "mode": "gemini_enterprise", "gemini_enabled": True, "executor": "manual",
        })
        retrieval = result.get("retrieval") or {}
        generation = result.get("generation") or {}
        cited = {row["chunk_id"] for row in retrieval.get("citations") or []}
        missing = retrieval.get("missing_aspects") or []
        calls = result.get("orchestration", {}).get("model_requests", 0)
        semantic = (generation.get("semantic_verification") or {}).get("status")
        status = result.get("status")
        if case_id == "graphics_grounded":
            passed = (status == "answered" and bool(result.get("answer"))
                      and bool(cited) and cited <= set(retrieval.get("selected_context") or [])
                      and generation.get("llm_actually_called") is True
                      and calls > 0 and semantic == "supported")
        else:
            passed = (status == "insufficient_evidence" and result.get("answer") is None
                      and "project_format" in missing and calls == 0)
        actual = {
            "status": status, "model_requests": calls, "semantic_verification": semantic,
            "provider_call_state": generation.get("provider_call_state"),
            "cited_chunk_ids": sorted(cited), "missing_aspects": missing,
        }
    except Exception as exc:
        passed, actual = False, {"status": "request_error", "error_type": type(exc).__name__}
    return {"status": "LIVE_PASS" if passed else "LIVE_FAIL",
            "elapsed_ms": round((perf_counter() - started) * 1000, 2), "actual": actual}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    rows = {case_id: [] for case_id in CASES}
    with TestClient(app, base_url=BASE, client=("127.0.0.1", 50133)) as client:
        for number in range(1, args.attempts + 1):
            for case_id, question in CASES.items():
                attempt = run_attempt(client, case_id, question)
                rows[case_id].append(attempt)
                print(f"{case_id} #{number}: {attempt['status']} {attempt['actual']}", flush=True)
    passed = sum(row["status"] == "LIVE_PASS" for attempts in rows.values() for row in attempts)
    total = len(CASES) * args.attempts
    files = sorted({*SOURCE_FILES, "scripts/run_week13_gemini_benchmark.py", "nutn_agent/generation.py"})
    report = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "source_sha256": {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in files},
        "model": _load_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        "mode": "gemini_enterprise", "executor": "manual", "attempts_per_case": args.attempts,
        "status": "LIVE_PASS" if passed == total else "LIVE_FAIL",
        "passed": passed, "total": total,
        "cases": [{"id": case_id, "question": question, "attempts": rows[case_id]}
                  for case_id, question in CASES.items()],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return int(passed != total)


if __name__ == "__main__":
    raise SystemExit(main())
