import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nutn_agent.agent import (
    default_read_proposal,
    default_write_proposal,
    run_fixture_flow,
    run_gemini_flow,
)
from nutn_agent.mcp import McpServer
from nutn_agent.tool_use import ToolError, arguments_digest, load_tool_host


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
    def gemini_response(self, *, text="", calls=()):
        return SimpleNamespace(
            text=text,
            function_calls=[SimpleNamespace(name=name, args=args) for name, args in calls],
            candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[]))],
        )

    def scripted_client(self, *responses):
        client = Mock()
        client.models.generate_content.side_effect = responses
        return client

    def test_model_mixed_or_duplicate_write_batch_is_blocked_before_mutation(self):
        write = default_write_proposal("week5-batch-write-001")
        for calls in (
            [(write["name"], write["arguments"]),
             (write["name"], {**write["arguments"], "request_id": "week5-batch-write-002"})],
            [(write["name"], write["arguments"]),
             ("read_course_data", {"course_id": "computer-graphics"})],
        ):
            with self.subTest(calls=calls):
                client = self.scripted_client(self.gemini_response(calls=calls))
                result = run_gemini_flow("請保存草稿。", self.host, confirmed=True,
                                         client_factory=lambda: client)
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["trace"]["stop_layer"], "host_preflight")
                self.assertFalse(self.store.exists())
                self.assertEqual(client.models.generate_content.call_count, 1)

    def test_saved_write_with_empty_model_reply_reports_host_provenance(self):
        write = default_write_proposal("week5-empty-final-001")
        client = self.scripted_client(
            self.gemini_response(calls=[(write["name"], write["arguments"])]),
            self.gemini_response(),
        )
        result = run_gemini_flow("請保存草稿。", self.host, confirmed=True,
                                 confirmation_digest=arguments_digest(write["arguments"]),
                                 client_factory=lambda: client)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["trace"]["live_status"], "LIVE_FAIL")
        self.assertEqual(result["trace"]["stop_reason"], "empty_reply")
        self.assertEqual(result["trace"]["answer_provenance"], "host_verified_status")
        self.assertIsNone(result["trace"]["model_summary"])
        self.assertIn("已保存", result["answer"])
        self.assertEqual(len(json.loads(self.store.read_text(encoding="utf-8"))), 1)
        self.assertEqual(client.models.generate_content.call_count, 2)

    def test_exact_status_followup_completes_without_duplicate_write(self):
        write = default_write_proposal("week5-status-followup-001")
        client = self.scripted_client(
            self.gemini_response(calls=[(write["name"], write["arguments"])]),
            self.gemini_response(calls=[("get_plan_draft_status",
                                         {"request_id": write["arguments"]["request_id"]})]),
            self.gemini_response(text="草稿已保存。"),
        )
        with patch.object(self.host, "call", wraps=self.host.call) as host_call:
            result = run_gemini_flow("請保存草稿。", self.host, confirmed=True,
                                     confirmation_digest=arguments_digest(write["arguments"]),
                                     client_factory=lambda: client)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["trace"]["live_status"], "LIVE_PASS")
        self.assertEqual(result["trace"]["continuation_count"], 1)
        self.assertEqual(result["answer"], "草稿已保存。")
        self.assertEqual(len(json.loads(self.store.read_text(encoding="utf-8"))), 1)
        self.assertEqual(client.models.generate_content.call_count, 3)
        self.assertEqual(sum(call.args[0] == "save_plan_draft" for call in host_call.call_args_list), 1)

    def test_followup_write_is_not_executed_and_provider_failure_preserves_saved_status(self):
        for index in range(2):
            with self.subTest(index=index):
                write = default_write_proposal(f"week5-unwanted-followup-00{index + 1}")
                final = (self.gemini_response(calls=[("save_plan_draft", default_write_proposal(
                    "week5-unwanted-followup-003")["arguments"])]) if index == 0
                         else RuntimeError("synthetic provider failure"))
                client = self.scripted_client(
                    self.gemini_response(calls=[(write["name"], write["arguments"])]), final)
                with patch.object(self.host, "call", wraps=self.host.call) as host_call:
                    result = run_gemini_flow("請保存草稿。", self.host, confirmed=True,
                                             confirmation_digest=arguments_digest(write["arguments"]),
                                             client_factory=lambda: client)
                self.assertEqual(result["status"], "completed")
                self.assertEqual(result["trace"]["live_status"], "LIVE_FAIL")
                self.assertEqual(result["trace"]["answer_provenance"], "host_verified_status")
                self.assertEqual(len(json.loads(self.store.read_text(encoding="utf-8"))), index + 1)
                self.assertEqual(client.models.generate_content.call_count, 2)
                self.assertEqual(sum(call.args[0] == "save_plan_draft" for call in host_call.call_args_list), 1)

    def test_empty_first_reply_and_unrelated_status_never_pass(self):
        client = self.scripted_client(self.gemini_response())
        result = run_gemini_flow("請回答。", self.host, client_factory=lambda: client)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["trace"]["live_status"], "LIVE_FAIL")
        self.assertFalse(self.store.exists())

        write = default_write_proposal("week5-unrelated-status-001")
        client = self.scripted_client(
            self.gemini_response(calls=[(write["name"], write["arguments"])]),
            self.gemini_response(calls=[("get_plan_draft_status", {"request_id": "another-request"})]),
        )
        with patch.object(self.host, "call", wraps=self.host.call) as host_call:
            result = run_gemini_flow("請保存草稿。", self.host, confirmed=True,
                                     confirmation_digest=arguments_digest(write["arguments"]),
                                     client_factory=lambda: client)
        self.assertEqual(result["trace"]["live_status"], "LIVE_FAIL")
        self.assertEqual(result["trace"]["stop_reason"], "unsafe_followup_tool")
        self.assertEqual(sum(call.args[0] == "get_plan_draft_status" for call in host_call.call_args_list), 1)
        self.assertEqual(host_call.call_args_list[-1].args[1],
                         {"request_id": write["arguments"]["request_id"]})

    def test_status_read_failure_after_write_reports_unknown_outcome(self):
        write = default_write_proposal("week5-status-failure-001")
        client = self.scripted_client(
            self.gemini_response(calls=[(write["name"], write["arguments"])]),
            self.gemini_response(calls=[("get_plan_draft_status",
                                         {"request_id": write["arguments"]["request_id"]})]),
        )
        original_call = self.host.call

        def status_fails(name, arguments, *, confirmed=False, confirmation_digest=None):
            if name == "get_plan_draft_status":
                raise ToolError("STORE_UNAVAILABLE", "status unavailable", result_unknown=True)
            return original_call(name, arguments, confirmed=confirmed,
                                 confirmation_digest=confirmation_digest)

        with patch.object(self.host, "call", side_effect=status_fails):
            result = run_gemini_flow("請保存草稿。", self.host, confirmed=True,
                                     confirmation_digest=arguments_digest(write["arguments"]),
                                     client_factory=lambda: client)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["trace"]["live_status"], "LIVE_FAIL")
        self.assertEqual(result["trace"]["write_outcome"], "unknown")
        self.assertEqual(result["trace"]["stop_layer"], "host_status")
        self.assertEqual(len(json.loads(self.store.read_text(encoding="utf-8"))), 1)

    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = Path(self.tempdir.name) / "plan-drafts.json"
        self.host = load_tool_host(ROOT, store_path=self.store)
        self.mcp = McpServer(self.host)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_mcp_tools_list_exposes_read_only_tools_only(self):
        response = self.mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert response is not None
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
        assert response is not None
        content = response["result"]["structuredContent"]
        assert response is not None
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
        digest = arguments_digest(arguments)
        first = self.host.call("save_plan_draft", arguments, confirmed=True, confirmation_digest=digest)
        second = self.host.call("save_plan_draft", arguments, confirmed=True, confirmation_digest=digest)
        records = json.loads(self.store.read_text(encoding="utf-8"))
        self.assertEqual(first["draft_id"], second["draft_id"])
        self.assertFalse(first["replayed"])
        self.assertTrue(second["replayed"])
        self.assertEqual(1, len(records))

    def test_failed_write_is_not_retried_and_reports_unknown_result(self):
        arguments = {
            "request_id": "week5-write-fail-001",
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "",
        }
        with patch("nutn_agent.tool_use._atomic_json", side_effect=OSError("disk full")) as write:
            with self.assertRaises(ToolError) as caught:
                self.host.call("save_plan_draft", arguments, confirmed=True,
                               confirmation_digest=arguments_digest(arguments))
        self.assertEqual(1, write.call_count)
        self.assertEqual("WRITE_FAILED_UNKNOWN", caught.exception.code)
        self.assertTrue(caught.exception.result_unknown)

    def test_confirmed_write_accepts_empty_plan_note(self):
        arguments = {
            "request_id": "week5-empty-note-001",
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "",
        }
        result = self.host.call("save_plan_draft", arguments, confirmed=True,
                                confirmation_digest=arguments_digest(arguments))
        self.assertTrue(result["persisted"])
        self.assertEqual("", result["plan_note"])

    def test_reusing_request_id_with_different_payload_stops(self):
        arguments = {
            "request_id": "week5-idempotency-002",
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "第一版。",
        }
        self.host.call("save_plan_draft", arguments, confirmed=True,
                       confirmation_digest=arguments_digest(arguments))
        changed = {**arguments, "plan_note": "不應覆蓋第一版。"}
        with self.assertRaises(ToolError) as raised:
            self.host.call("save_plan_draft", changed, confirmed=True,
                           confirmation_digest=arguments_digest(changed))
        self.assertEqual("IDEMPOTENCY_KEY_REUSED", raised.exception.code)

    def test_unknown_mcp_write_is_not_exposed(self):
        response = self.mcp.handle({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "save_plan_draft", "arguments": {}},
        })
        assert response is not None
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
        completed = run_fixture_flow(self.host, proposal, confirmed=True,
                                     confirmation_digest=blocked["error"]["details"]["arguments_digest"])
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
