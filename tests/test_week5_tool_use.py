import json
import tempfile
import unittest
from pathlib import Path

from nutn_agent.agent import (
    default_read_proposal,
    default_write_proposal,
    run_fixture_flow,
    run_gemini_flow,
)
from nutn_agent.mcp import McpServer
from nutn_agent.tool_use import ToolError, load_tool_host


ROOT = Path(__file__).resolve().parents[1]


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


class Week5ToolUseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = Path(self.tempdir.name) / "plan-drafts.json"
        self.host = load_tool_host(ROOT, store_path=self.store)
        self.mcp = McpServer(self.host)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_mcp_tools_list_exposes_read_only_tools_only(self):
        response = self.mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        tools = response["result"]["tools"]
        self.assertEqual(
            ["read_course_data", "get_plan_draft_status"],
            [tool["name"] for tool in tools],
        )
        self.assertTrue(all("inputSchema" in tool for tool in tools))

    def test_mcp_tools_call_returns_course_evidence(self):
        response = self.mcp.handle({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "read_course_data", "arguments": {"course_id": "computer-graphics"}},
        })
        content = response["result"]["structuredContent"]
        self.assertFalse(response["result"]["isError"])
        self.assertEqual("computer-graphics", content["course"]["course_id"])
        self.assertEqual("115-1", content["source"]["source_version"])
        self.assertTrue(content["course"]["chunks"])

    def test_read_course_data_accepts_catalog_course_id(self):
        result = self.host.call("read_course_data", {"course_id": "operating-systems"})
        self.assertEqual("作業系統", result["course"]["title"])
        self.assertEqual("nutn-csie-os-1151", result["source"]["source_id"])

    def test_write_requires_confirmation_and_does_not_write_when_rejected(self):
        arguments = {
            "request_id": "week5-confirmation-001",
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "先閱讀課綱，再評估是否安排。",
        }
        with self.assertRaises(ToolError) as raised:
            self.host.call("save_plan_draft", arguments)
        self.assertEqual("CONFIRMATION_REQUIRED", raised.exception.code)
        self.assertFalse(self.store.exists())

    def test_confirmed_write_is_idempotent(self):
        arguments = {
            "request_id": "week5-idempotency-001",
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "保留一份修課規劃草稿。",
        }
        first = self.host.call("save_plan_draft", arguments, confirmed=True)
        second = self.host.call("save_plan_draft", arguments, confirmed=True)
        records = json.loads(self.store.read_text(encoding="utf-8"))
        self.assertEqual(first["draft_id"], second["draft_id"])
        self.assertFalse(first["replayed"])
        self.assertTrue(second["replayed"])
        self.assertEqual(1, len(records))

    def test_confirmed_write_accepts_empty_plan_note(self):
        result = self.host.call(
            "save_plan_draft",
            {
                "request_id": "week5-empty-note-001",
                "course_id": "computer-graphics",
                "semester": "116-1",
                "plan_note": "",
            },
            confirmed=True,
        )
        self.assertTrue(result["persisted"])
        self.assertEqual("", result["plan_note"])

    def test_reusing_request_id_with_different_payload_stops(self):
        arguments = {
            "request_id": "week5-idempotency-002",
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "第一版。",
        }
        self.host.call("save_plan_draft", arguments, confirmed=True)
        with self.assertRaises(ToolError) as raised:
            self.host.call(
                "save_plan_draft",
                {**arguments, "plan_note": "不應覆蓋第一版。"},
                confirmed=True,
            )
        self.assertEqual("IDEMPOTENCY_KEY_REUSED", raised.exception.code)

    def test_unknown_mcp_write_is_not_exposed(self):
        response = self.mcp.handle({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "save_plan_draft", "arguments": {}},
        })
        self.assertEqual(-32602, response["error"]["code"])

    def test_fixture_flow_keeps_model_host_and_function_response_trace(self):
        result = run_fixture_flow(self.host, default_read_proposal())
        trace = result["trace"]
        self.assertEqual("LIVE_NOT_RUN", trace["live_status"])
        self.assertEqual("read_course_data", trace["model_proposal"]["name"])
        self.assertEqual("passed", trace["host_validation"])
        self.assertEqual(trace["tool_result"], trace["function_response"]["result"])
        self.assertIn("唯讀查詢", trace["model_summary"])

    def test_fixture_write_flow_stops_before_confirmation_and_then_saves(self):
        proposal = default_write_proposal("week5-fixture-write-001")
        blocked = run_fixture_flow(self.host, proposal)
        self.assertEqual("blocked", blocked["status"])
        self.assertEqual("CONFIRMATION_REQUIRED", blocked["error"]["code"])
        completed = run_fixture_flow(self.host, proposal, confirmed=True)
        self.assertEqual("completed", completed["status"])
        self.assertFalse(completed["result"]["replayed"])

    def test_gemini_429_failure_is_reproducible_and_stops_without_retry(self):
        result = run_gemini_flow(
            "請讀取課程資料。",
            self.host,
            client_factory=lambda: _FailingGeminiClient(
                RuntimeError("RESOURCE_EXHAUSTED: quota exceeded",)
            ),
        )
        self.assertEqual("failed", result["status"])
        self.assertEqual("LIVE_FAIL", result["trace"]["live_status"])
        self.assertEqual("GEMINI_429", result["error"]["code"])
        self.assertTrue(result["error"]["retryable"])
        self.assertEqual(0, result["trace"]["retries"])
        self.assertEqual("gemini_provider", result["trace"]["stop_layer"])

    def test_gemini_timeout_failure_is_reproducible_and_stops_without_retry(self):
        result = run_gemini_flow(
            "請讀取課程資料。",
            self.host,
            client_factory=lambda: _FailingGeminiClient(TimeoutError("deadline exceeded")),
        )
        self.assertEqual("failed", result["status"])
        self.assertEqual("LIVE_FAIL", result["trace"]["live_status"])
        self.assertEqual("GEMINI_TIMEOUT", result["error"]["code"])
        self.assertTrue(result["error"]["retryable"])
        self.assertEqual(0, result["trace"]["retries"])
        self.assertEqual("gemini_provider", result["trace"]["stop_layer"])


if __name__ == "__main__":
    unittest.main()
