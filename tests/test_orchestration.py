import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nutn_agent import web
from nutn_agent.generation import GenerationError
from nutn_agent.web import answer_question


CASES = [
    ("計算機圖學的課綱主題和期末專題成果是什麼？", "computer-graphics", "answered"),
    ("這門課會帶我從 OpenGL 學到哪些圖學技術？", "computer-graphics", "answered"),
    ("期末專題一定要用 Unity 做 3D 遊戲嗎？", "computer-graphics", "insufficient_evidence"),
    ("我還差多少畢業學分？", "computer-graphics", "unsupported"),
    ("課程內容是什麼？", "data-structures", "answered"),
]


def comparable(response):
    retrieval = response.get("retrieval") or {}
    return {"status": response["status"], "answer": response["answer"],
            "selected_context": retrieval.get("selected_context"),
            "citations": retrieval.get("citations"), "missing_aspects": retrieval.get("missing_aspects"),
            "generation": response["generation"], "tool_use": response["tool_use"]}


class OrchestrationTests(unittest.TestCase):
    def test_the_evidence_script_still_runs_offline(self):
        from scripts.run_week6_orchestration_evidence import main
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            output = Path(directory) / "week06.json"
            with patch("sys.argv", ["week06", "--output", str(output)]):
                self.assertEqual(main(), 0)
            evidence = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(evidence["live_status"], "LIVE_NOT_RUN")
        self.assertEqual([case["comparison"] for case in evidence["offline"]], ["PASS"] * 5)

    def test_http_entrypoint_and_invalid_executor(self):
        from fastapi.testclient import TestClient
        from nutn_agent.web import app

        with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100)) as client:
            for executor in (None, "manual", "langgraph", "invalid"):
                body = {"question": CASES[0][0]} | ({"executor": executor} if executor else {})
                response = client.post("/api/ask", json=body,
                                       headers={"Origin": "http://127.0.0.1:8765"})
                if executor == "invalid":
                    self.assertEqual(response.status_code, 400)
                else:
                    payload = response.json()
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(payload["status"], "answered")
                    self.assertEqual(payload["orchestration"]["executor"], executor or "langgraph")

    def test_five_cases_have_equal_contract_and_stop_path(self):
        for question, course, status in CASES:
            with self.subTest(question=question):
                manual = answer_question(question, course_id=course, executor="manual")
                graph = answer_question(question, course_id=course)
                self.assertEqual(manual["status"], status)
                self.assertEqual(comparable(manual), comparable(graph))
                self.assertEqual([n["name"] for n in manual["orchestration"]["nodes"]],
                                 [n["name"] for n in graph["orchestration"]["nodes"]])
                self.assertEqual(graph["orchestration"]["model_requests"], 0)
                self.assertIsNotNone(graph["orchestration"]["framework_version"])

    def test_gate_and_tool_failure_never_generate(self):
        for executor in ("manual", "langgraph"):
            for question, course, expected in ((CASES[2][0], "computer-graphics", "insufficient_evidence"),
                                               (CASES[0][0], "unknown", "tool_failed")):
                with self.subTest(executor=executor, status=expected), patch("nutn_agent.web.generate") as generate:
                    response = answer_question(question, "gemini_enterprise", course, executor)
                    self.assertEqual(response["status"], expected)
                    generate.assert_not_called()
                    self.assertNotIn("generate", [n["name"] for n in response["orchestration"]["nodes"]])

    def test_provider_failure_stops_after_one_attempt(self):
        for executor in ("manual", "langgraph"):
            for error in ("429 RESOURCE_EXHAUSTED", "timeout"):
                with self.subTest(executor=executor, error=error), patch("nutn_agent.web.generate", side_effect=GenerationError(error, request_sent=True)) as generate:
                    response = answer_question(CASES[0][0], "gemini_enterprise", executor=executor)
                    self.assertEqual(response["status"], "generation_failed")
                    self.assertEqual(response["orchestration"]["model_requests"], 1)
                    self.assertEqual(response["orchestration"]["retries"], 0)
                    self.assertEqual(generate.call_count, 1)

    def test_retried_verifier_failure_propagates_safe_diagnostics_without_answer(self):
        diagnostic = {"stage": "semantic_verification", "category": "temporary_service",
                      "error_type": "ServerError", "provider_code": 503, "stage_elapsed_ms": 31000.0}
        error = GenerationError("Gemini 服務暫時無法完成驗證或回答；請稍後重試。",
                                request_sent=True, model_requests=3, retries=1,
                                diagnostics=diagnostic)
        for executor in ("manual", "langgraph"):
            with self.subTest(executor=executor), patch("nutn_agent.web.generate", side_effect=error):
                response = answer_question(CASES[0][0], "gemini_enterprise", executor=executor)
            self.assertEqual(response["status"], "generation_failed")
            self.assertIsNone(response["answer"])
            self.assertEqual(response["orchestration"]["model_requests"], 3)
            self.assertEqual(response["orchestration"]["retries"], 1)
            self.assertEqual(response["generation"]["diagnostics"], diagnostic)

    def test_invalid_executor_rejected_before_io(self):
        for executor in ("other", None, {}, True):
            with self.subTest(executor=executor), patch("nutn_agent.web.load_data") as load:
                with self.assertRaises(ValueError):
                    answer_question(CASES[0][0], executor=executor)  # ty: ignore[invalid-argument-type]  # Deliberately invalid input.
                load.assert_not_called()

    def test_langgraph_never_traces_to_langsmith(self):
        from langsmith.utils import tracing_is_enabled
        seen = []
        real = web.run_query
        def spy(*args, **kwargs):
            seen.append(bool(tracing_is_enabled()))
            return real(*args, **kwargs)
        with patch.dict("os.environ", {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": "fixture"}), \
                patch("nutn_agent.web.run_query", side_effect=spy):
            answer_question(CASES[0][0])
        self.assertEqual(seen, [False])

    def test_request_state_is_not_shared(self):
        def ask(index):
            return answer_question(CASES[index % 2][0], executor="langgraph")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(ask, range(4)))
        self.assertEqual(len({r["orchestration"]["run_id"] for r in results}), 4)
        self.assertTrue(all(len(r["orchestration"]["nodes"]) == 5 for r in results))

    def test_sdk_has_bounded_timeout_and_no_retry(self):
        from nutn_agent.gemini_gateway import open_client
        with patch("google.genai.Client") as client:
            open_client("fixture-project", "global")
            options = client.call_args.kwargs["http_options"]
            self.assertEqual(options.timeout, 30000)
            self.assertEqual(options.retry_options.attempts, 1)
