"""Public/synthetic fixtures for branching and pause/resume; never calls a model."""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nutn_agent.planning_workflow import planning_workflow


def main():
    cases = [
        ("plan", "幫我規劃候選課程", {"entry_year": 112, "completed_course_ids": ["data-structures"], "max_credits": 6}),
        ("rules", "畢業規則有哪些？", {"entry_year": 112}),
        ("course", "想查看課綱內容", {"course_id": "computer-graphics"}),
    ]
    evidence = []
    for intent, question, supplements in cases:
        runs = []
        for executor in ("manual", "langgraph"):
            paused = planning_workflow({"question": question, "executor": executor})
            assert paused["status"] == "needs_input", paused
            assert paused["intent"] == intent
            complete = planning_workflow({"session_id": paused["session_id"], "supplements": supplements})
            assert complete["status"] == "completed", complete
            assert complete["orchestration"]["pause_count"] >= 1
            assert complete["orchestration"]["resume_count"] == 1
            assert complete["orchestration"]["model_requests"] == 0
            runs.append({"paused": paused, "completed": complete})
        assert runs[0]["completed"]["result"] == runs[1]["completed"]["result"]
        evidence.append({"case_id": intent, "comparison": "PASS", "runs": runs})
    output = ROOT / "artifacts/week06-planning-workflow-evidence.json"
    output.write_text(json.dumps({
        "created_at": datetime.now(timezone.utc).isoformat(),
        "test_kind": "public_and_synthetic_fixture", "live_status": "LIVE_NOT_RUN", "model_requests": 0,
        "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in (
            "nutn_agent/planning_workflow.py", "data/planning/graduation_rules_112.json", "data/source_registry.json")},
        "cases": evidence,
        "limitations": ["No real student records or Gemini calls.", "Not a formal graduation audit or proof of future course availability.", "Browser visual validation not performed."],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: 3 branches x 2 executors, pause/resume, zero model requests; {output.name}")


if __name__ == "__main__":
    main()
