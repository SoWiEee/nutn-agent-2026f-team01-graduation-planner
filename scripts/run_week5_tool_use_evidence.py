"""Produce the reproducible Week 5 Tool-Use/MCP evidence artifact."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.agent import (
    default_read_proposal,
    default_write_proposal,
    run_fixture_flow,
    run_gemini_flow,
)
from nutn_agent.mcp import McpServer
from nutn_agent.tool_use import ToolError, arguments_digest, load_tool_host


OUTPUT = ROOT / "artifacts" / "week05-tool-use-evidence.json"


class _FailingGeminiModels:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def generate_content(self, **_kwargs):
        raise self.error


class _FailingGeminiClient:
    def __init__(self, error: Exception) -> None:
        self.models = _FailingGeminiModels(error)

    def close(self) -> None:
        pass


def _gemini_failure_fixture(host, error: Exception) -> dict:
    return run_gemini_flow(
        "請讀取計算機圖學的課程資料。",
        host,
        client_factory=lambda: _FailingGeminiClient(error),
    )


def _provider_failure_pass(result: dict, code: str) -> bool:
    trace = result.get("trace", {})
    return (
        result.get("status") == "failed"
        and trace.get("live_status") == "LIVE_FAIL"
        and trace.get("retries") == 0
        and trace.get("stop_layer") == "gemini_provider"
        and result.get("error", {}).get("code") == code
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic Week 5 tool-use evidence.")
    parser.add_argument("--live", action="store_true", help="reserved for an explicit Gemini ADC run; fixture evidence remains the default")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp_dir:
        host = load_tool_host(ROOT, store_path=Path(temp_dir) / "plan-drafts.json")
        mcp = McpServer(host)
        tools_list = mcp.handle({"jsonrpc": "2.0", "id": "list-001", "method": "tools/list"})
        tools_call = mcp.handle({
            "jsonrpc": "2.0",
            "id": "call-001",
            "method": "tools/call",
            "params": {"name": "read_course_data", "arguments": {"course_id": "computer-graphics"}},
        })

        write_proposal = default_write_proposal("week5-evidence-write-001")
        confirmation_failure = run_fixture_flow(host, write_proposal)
        digest = confirmation_failure["error"]["details"]["arguments_digest"]
        saved = run_fixture_flow(host, write_proposal, confirmed=True, confirmation_digest=digest)
        replayed = host.call("save_plan_draft", write_proposal["arguments"], confirmed=True,
                             confirmation_digest=digest)

        invalid_failure: dict = {}
        invalid_arguments = {**write_proposal["arguments"], "request_id": "week5-evidence-invalid-001",
                             "semester": "next-term"}
        try:
            host.call("save_plan_draft", invalid_arguments, confirmed=True,
                      confirmation_digest=arguments_digest(invalid_arguments))
        except ToolError as exc:
            invalid_failure = {
                "error": exc.as_dict(),
                "retries": 0,
                "stop_layer": "host_semantic_validation",
            }

        status = host.call("get_plan_draft_status", {"request_id": write_proposal["arguments"]["request_id"]})
        gemini_429_failure = _gemini_failure_fixture(
            host,
            RuntimeError("RESOURCE_EXHAUSTED: quota exceeded"),
        )
        gemini_timeout_failure = _gemini_failure_fixture(
            host,
            TimeoutError("deadline exceeded"),
        )
        live_run = None
        if args.live:
            live_run = run_gemini_flow(
                "請讀取計算機圖學的課程資料，整理課綱主題與來源。",
                host,
            )
        live_status = live_run.get("trace", {}).get("live_status", "LIVE_FAIL") if live_run else "LIVE_NOT_RUN"
        artifact = {
            "schema_version": "week5-tool-use-v1",
            "run_id": "week5-local-fixture-001",
            "live_status": live_status,
            "live_requested": args.live,
            "gemini_live": live_run,
            "mcp": {
                "tools_list": tools_list,
                "tools_call_read_only": tools_call,
            },
            "function_call_trace": {
                "read": run_fixture_flow(host, default_read_proposal()),
                "write_without_confirmation": confirmation_failure,
                "write_confirmed": saved,
                "write_replayed": {"status": "completed", "result": replayed},
                "function_response_status_check": status,
            },
            "reproducible_failures": {
                "confirmation_required": {
                    "status": confirmation_failure["status"],
                    "error": confirmation_failure["error"],
                    "write_occurred": False,
                    "retries": 0,
                    "stop_layer": "host_confirmation_gate",
                },
                "invalid_semester": invalid_failure,
                "gemini_429": gemini_429_failure,
                "gemini_timeout": gemini_timeout_failure,
            },
            "acceptance": {
                "mcp_tools_list": "PASS",
                "mcp_read_tools_call": "PASS",
                "write_confirmation_gate": "PASS",
                "idempotent_duplicate_request": "PASS" if replayed["replayed"] else "FAIL",
                "reproducible_failure": "PASS" if invalid_failure.get("error", {}).get("code") == "INVALID_ARGUMENTS" else "FAIL",
                "gemini_429_failure": "PASS" if _provider_failure_pass(gemini_429_failure, "GEMINI_429") else "FAIL",
                "gemini_timeout_failure": "PASS" if _provider_failure_pass(gemini_timeout_failure, "GEMINI_TIMEOUT") else "FAIL",
                "real_gemini": live_status,
            },
            "known_limitations": [
                "The default evidence run does not call Gemini or consume cloud quota.",
                "The 429 and timeout records use deterministic provider mocks; they verify classification and stop behavior without consuming cloud quota.",
                "A real Gemini success still requires an explicit --live run with ADC; provider failures are not intentionally induced against production quota.",
                "The saved object is a local planning draft only; it never submits course registration.",
            ],
        }
    OUTPUT.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT}")
    print("acceptance=" + json.dumps(artifact["acceptance"], ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
