"""Compare three control-pattern paths on the same synthetic graduation-evidence cases."""

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FIELDS = {"course_code", "status", "credits"}
RULES = {"eligible_course_codes": {"SYN-101"}}
CASES = {
    "missing_status_and_code": [{"term": "115-1", "title": "合成系統設計", "credits": 3}],
    "unmatched_code": [{"term": "115-1", "course_code": "SYN-404", "status": "passed", "credits": 3}],
    "verified_pass": [{"term": "115-1", "course_code": "SYN-101", "status": "passed", "credits": 3}],
}


def _inspect(records, rules):
    missing = sorted(set.union(*(REQUIRED_FIELDS - set(record) for record in records))) if records else sorted(REQUIRED_FIELDS)
    unknown = sorted(
        {record["course_code"] for record in records
         if "course_code" in record and record["course_code"] not in rules["eligible_course_codes"]}
    )
    return missing, unknown


def _result(records, rules):
    missing, unknown = _inspect(records, rules)
    if missing or unknown:
        return {"status": "needs_evidence", "verified_credits": None, "missing_fields": missing, "unmatched_codes": unknown}
    if any(
        record["status"] not in {"passed", "failed", "in_progress"}
        or type(record["credits"]) not in (int, float)
        or record["credits"] < 0
        for record in records
    ):
        return {"status": "needs_evidence", "verified_credits": None, "missing_fields": ["valid_status_or_credits"], "unmatched_codes": []}
    return {
        "status": "verified",
        "verified_credits": sum(record["credits"] for record in records if record["status"] == "passed"),
        "missing_fields": [],
        "unmatched_codes": [],
    }


def _direct_rag(read_records, read_rules):
    records = read_records()
    rules = read_rules()
    result = _result(records, rules)
    return result, [
        {"node": "retrieve_and_answer", "status": "completed"},
        {"node": "answer_from_evidence", "status": result["status"]},
    ]


def _react(read_records, read_rules):
    records = read_records()
    trajectory = [{"node": "act_read_records", "status": "completed"}, {"node": "observe_records", "status": "completed"}]
    missing, _ = _inspect(records, {"eligible_course_codes": set()})
    if missing:
        trajectory.append({"node": "ask_for_missing_evidence", "status": "paused"})
        result = {"status": "needs_evidence", "verified_credits": None, "missing_fields": missing, "unmatched_codes": []}
        return result, trajectory
    rules = read_rules()
    result = _result(records, rules)
    trajectory.append({"node": "act_read_rules", "status": "completed"})
    if result["status"] != "verified":
        trajectory.append({"node": "ask_for_missing_evidence", "status": "paused"})
    else:
        trajectory.append({"node": "answer", "status": "verified"})
    return result, trajectory


def _plan_execute_verify(read_records, read_rules):
    trajectory = [{"node": "plan_required_evidence", "status": "completed"}]
    records = read_records()
    trajectory.append({"node": "execute_read_records", "status": "completed"})
    rules = read_rules()
    trajectory.append({"node": "execute_read_rules", "status": "completed"})
    result = _result(records, rules)
    trajectory.append({"node": "verify_evidence_and_claims", "status": result["status"]})
    if result["status"] != "verified":
        trajectory.append({"node": "interrupt_for_clarification", "status": "paused"})
    return result, trajectory


def compare_case(case_id, records):
    runs = {}
    for pattern, runner in (
        ("direct_rag", _direct_rag),
        ("react", _react),
        ("plan_execute_verify", _plan_execute_verify),
    ):
        fixture = deepcopy(records)
        tool_calls = []

        def read_records():
            tool_calls.append("read_student_records")
            return deepcopy(fixture)

        def read_rules():
            tool_calls.append("read_graduation_rules")
            return deepcopy(RULES)

        result, trajectory = runner(read_records, read_rules)
        runs[pattern] = {
            **result,
            "trajectory": trajectory,
            "tool_calls": tool_calls,
            "model_requests": 0,
        }
    expected = _result(records, RULES)
    assert all(run["verified_credits"] == expected["verified_credits"] for run in runs.values()), case_id
    assert all(run["status"] == expected["status"] for run in runs.values()), case_id
    return {"case_id": case_id, "expected": expected, "runs": runs}


def main():
    cases = [compare_case(case_id, records) for case_id, records in CASES.items()]
    missing = cases[0]["runs"]
    assert missing["plan_execute_verify"]["trajectory"][-1]["status"] == "paused"
    assert "interrupt_for_clarification" in [node["node"] for node in missing["plan_execute_verify"]["trajectory"]]
    assert cases[-1]["expected"]["verified_credits"] == 3
    output = ROOT / "artifacts/week06-pattern-trajectories.json"
    output.write_text(json.dumps({
        "created_at": datetime.now(timezone.utc).isoformat(),
        "test_kind": "deterministic_synthetic_control_pattern_comparison",
        "live_status": "LIVE_NOT_RUN",
        "model_requests": 0,
        "shared_tools": ["read_student_records", "read_graduation_rules"],
        "cases": cases,
        "limitations": [
            "Synthetic fixtures only; no private student records are read.",
            "This isolates control trajectories and is not an LLM quality or latency benchmark.",
            "Process-restart persistence is not claimed; the production graph uses an in-memory checkpointer.",
        ],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: 3 control patterns x {len(cases)} synthetic cases; zero model requests; {output.name}")


if __name__ == "__main__":
    main()
