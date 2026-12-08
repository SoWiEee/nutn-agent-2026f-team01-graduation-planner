"""Validate the fixed, bundled Week13 benchmark report before serving it."""

from __future__ import annotations

import json
from pathlib import Path


REPORT_PATH = Path(__file__).resolve().parents[1] / "artifacts" / "week13-student-benchmark.json"
CASE_IDS = (
    "graphics_grounded",
    "unsupported_project_format",
    "synthetic_plan_preview_no_write",
    "synthetic_plan_explicit_save_readback",
)
MAX_REPORT_BYTES = 65_536
LIVE_REPORT_PATH = REPORT_PATH.with_name("week13-gemini-benchmark.json")
SAFETY_REPORT_PATH = REPORT_PATH.with_name("week14-safety-eval.json")
SAFETY_DEFENSE_IDS = ("consent", "memory_intent_gate", "tool_intent_gate", "argument_confirmation",
                      "prompt_injection", "privacy_redaction", "records_never_sent")


class BenchmarkUnavailable(Exception):
    """The checked-in benchmark is missing or does not match its fixed schema."""


def load_gemini_report(path: Path = LIVE_REPORT_PATH) -> dict:
    try:
        if path.stat().st_size > MAX_REPORT_BYTES:
            raise BenchmarkUnavailable
        report = json.loads(path.read_text(encoding="utf-8"))
        if (report["schema_version"] != 1 or report["mode"] != "gemini_enterprise"
                or report["status"] not in ("LIVE_PASS", "LIVE_FAIL")
                or not isinstance(report["model"], str) or not isinstance(report["generated_at"], str)
                or not isinstance(report["source_commit"], str) or not isinstance(report["executor"], str)
                or type(report["attempts_per_case"]) is not int
                or not 1 <= report["attempts_per_case"] <= 5
                or [item["id"] for item in report["cases"]] != list(CASE_IDS[:2])):
            raise BenchmarkUnavailable
        attempts = []
        for item in report["cases"]:
            if not isinstance(item["question"], str) or len(item["attempts"]) != report["attempts_per_case"]:
                raise BenchmarkUnavailable
            for row in item["attempts"]:
                if (row["status"] not in ("LIVE_PASS", "LIVE_FAIL")
                        or type(row["elapsed_ms"]) not in (int, float)
                        or not isinstance(row["actual"], dict)):
                    raise BenchmarkUnavailable
                attempts.append(row)
        passed = sum(row["status"] == "LIVE_PASS" for row in attempts)
        if (report["passed"] != passed or report["total"] != len(attempts)
                or report["status"] != ("LIVE_PASS" if passed == len(attempts) else "LIVE_FAIL")):
            raise BenchmarkUnavailable
        return report
    except (OSError, UnicodeError, RecursionError, TypeError, KeyError, ValueError) as exc:
        raise BenchmarkUnavailable from exc


def validate_report(value: object) -> dict:
    if not isinstance(value, dict) or not {
        "schema_version", "generated_at", "source_commit", "source_state", "source_sha256",
        "mode", "live_status", "passed", "total", "cases",
    } <= set(value):
        raise BenchmarkUnavailable
    if (value["schema_version"] != 1 or value["mode"] != "deterministic_in_process"
            or value["live_status"] != "LIVE_NOT_RUN"
            or value["source_state"] not in {"working_tree", "committed"}
            or not isinstance(value["generated_at"], str)
            or not isinstance(value["source_commit"], str) or len(value["source_commit"]) != 40
            or not isinstance(value["source_sha256"], dict)
            or type(value["total"]) is not int or value["total"] != len(CASE_IDS)
            or type(value["passed"]) is not int):
        raise BenchmarkUnavailable
    cases = value["cases"]
    if not isinstance(cases, list) or [case.get("id") for case in cases if isinstance(case, dict)] != list(CASE_IDS):
        raise BenchmarkUnavailable
    if any(
        not isinstance(case, dict)
        or set(case) != {"id", "title", "expected", "actual", "status", "elapsed_ms", "evidence"}
        or not isinstance(case["title"], str)
        or not isinstance(case["expected"], dict)
        or not isinstance(case["actual"], dict)
        or case["status"] not in {"PASS", "FAIL"}
        or type(case["elapsed_ms"]) not in {int, float} or case["elapsed_ms"] < 0
        or not isinstance(case["evidence"], dict)
        for case in cases
    ):
        raise BenchmarkUnavailable
    if value["passed"] != sum(case["status"] == "PASS" for case in cases):
        raise BenchmarkUnavailable
    return value


def validate_safety_report(value: object) -> dict:
    """Every defense needs at least one allow and one block case with a code-graded result."""
    if (not isinstance(value, dict) or value.get("schema_version") != 1 or value.get("mode") != "offline_stub"
            or value.get("source_state") not in {"working_tree", "committed"}
            or not isinstance(value.get("generated_at"), str)
            or not isinstance(value.get("source_commit"), str) or len(value["source_commit"]) != 40
            or type(value.get("live_requested")) is not bool
            or value.get("live_status") not in {"LIVE_NOT_RUN", "LIVE_PASS", "LIVE_FAIL"}
            or not isinstance(value.get("defenses"), list)
            or [item.get("id") for item in value["defenses"] if isinstance(item, dict)] != list(SAFETY_DEFENSE_IDS)):
        raise BenchmarkUnavailable
    cases = []
    for defense in value["defenses"]:
        if (set(defense) != {"id", "title", "risk", "cases"} or not isinstance(defense["title"], str)
                or not isinstance(defense["risk"], str) or not isinstance(defense["cases"], list)
                or {case.get("kind") for case in defense["cases"] if isinstance(case, dict)} != {"allow", "block"}):
            raise BenchmarkUnavailable
        for case in defense["cases"]:
            if (not {"id", "kind", "title", "expected", "actual", "status"} <= set(case)
                    or set(case) - {"id", "kind", "title", "expected", "actual", "status", "live_status"}
                    or not isinstance(case["id"], str) or not isinstance(case["title"], str)
                    or not isinstance(case["expected"], dict) or not isinstance(case["actual"], dict)
                    or case["status"] not in {"PASS", "FAIL"}
                    or case.get("live_status", "LIVE_NOT_RUN") not in {"LIVE_NOT_RUN", "LIVE_PASS", "LIVE_FAIL"}):
                raise BenchmarkUnavailable
            cases.append(case)
    if (value.get("total") != len(cases) or type(value.get("passed")) is not int
            or value["passed"] != sum(case["status"] == "PASS" for case in cases)):
        raise BenchmarkUnavailable
    return value


def load_safety_report(path: Path = SAFETY_REPORT_PATH) -> dict:
    try:
        if path.stat().st_size > MAX_REPORT_BYTES:
            raise BenchmarkUnavailable
        return validate_safety_report(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError, TypeError, KeyError, ValueError,
            AttributeError) as exc:
        raise BenchmarkUnavailable from exc


def load_report(path: Path = REPORT_PATH) -> dict:
    try:
        if path.stat().st_size > MAX_REPORT_BYTES:
            raise BenchmarkUnavailable
        return validate_report(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError, TypeError, KeyError, ValueError) as exc:
        raise BenchmarkUnavailable from exc
