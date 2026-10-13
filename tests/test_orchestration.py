import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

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
    def test_http_entrypoint_and_invalid_executor(self):
        import json
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from nutn_agent.web import Handler

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            for executor in ("manual", "langgraph", "invalid"):
                body = json.dumps({"question": CASES[0][0], "executor": executor}).encode()
                request = Request(base + "/api/ask", data=body,
                                  headers={"Content-Type": "application/json", "Origin": base})
                if executor == "invalid":
                    with self.assertRaises(HTTPError) as caught:
                        urlopen(request)
                    self.assertEqual(caught.exception.code, 400)
                else:
                    with urlopen(request) as response:
                        payload = json.loads(response.read())
                    self.assertEqual(payload["status"], "answered")
                    self.assertEqual(payload["orchestration"]["executor"], executor)
        finally:
            server.shutdown()
            worker.join()
            server.server_close()

    def test_five_cases_have_equal_contract_and_stop_path(self):
        for question, course, status in CASES:
            with self.subTest(question=question):
                manual = answer_question(question, course_id=course)
                graph = answer_question(question, course_id=course, executor="langgraph")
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

    def test_invalid_executor_rejected_before_io(self):
        for executor in ("other", None, {}, True):
            with self.subTest(executor=executor), patch("nutn_agent.web.load_data") as load:
                with self.assertRaises(ValueError):
                    answer_question(CASES[0][0], executor=executor)
                load.assert_not_called()

    def test_request_state_is_not_shared(self):
        def ask(index):
            return answer_question(CASES[index % 2][0], executor="langgraph")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(ask, range(4)))
        self.assertEqual(len({r["orchestration"]["run_id"] for r in results}), 4)
        self.assertTrue(all(len(r["orchestration"]["nodes"]) == 5 for r in results))

    def test_sdk_has_bounded_timeout_and_no_retry(self):
        from nutn_agent.generation import _create_agent_platform_client
        with patch("google.genai.Client") as client:
            _create_agent_platform_client("fixture-project", "global")
            options = client.call_args.kwargs["http_options"]
            self.assertEqual(options.timeout, 30000)
            self.assertEqual(options.retry_options.attempts, 1)
