"""User-facing Week 4 web answers and evidence gate."""

import json
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from nutn_agent.web import Handler, answer_question, classify_question, load_data


class WebAnswerTests(unittest.TestCase):
    def test_rag_question_runs_read_course_tool_before_retrieval(self):
        result = answer_question("計算機圖學會學到哪些內容？")
        self.assertEqual("tool_executed", result["tool_use"]["status"])
        trace = result["tool_use"]["trace"]
        self.assertEqual("read_course_data", trace["model_proposal"]["name"])
        self.assertEqual("passed", trace["host_validation"])
        self.assertTrue(trace["tool_result"]["read_only"])
        self.assertEqual(trace["tool_result"], trace["function_response"]["result"])

    def test_fixed_question_reports_all_evidence(self):
        result = answer_question("計算機圖學的課綱主題和期末專題成果是什麼？")
        self.assertEqual(result["status"], "answered")
        self.assertEqual((result["retrieval"]["covered"], result["retrieval"]["total"]), (3, 3))
        self.assertEqual(result["generation"]["fact_coverage"], "3/3")
        self.assertFalse(result["generation"]["llm_actually_called"])
        self.assertEqual(len(result["retrieval"]["candidates"]), 3)

    def test_missing_project_format_stops_before_generation(self):
        result = answer_question("期末專題一定要用 Unity 做 3D 遊戲嗎？")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["answer"])
        self.assertEqual(result["retrieval"]["missing_aspects"], ["project_format"])
        self.assertFalse(result["generation"]["llm_actually_called"])

    def test_unrecognized_question_is_not_answered(self):
        result = answer_question("今天學校午餐吃什麼？")
        self.assertEqual(result["status"], "unsupported")
        self.assertIsNone(result["answer"])

    def test_graduation_question_is_out_of_scope(self):
        result = answer_question("我已修多少學分才能畢業？")
        self.assertEqual(result["status"], "unsupported")

    def test_custom_question_routes_to_topics(self):
        _, _, fixtures = load_data()
        case = classify_question("這門課會學到什麼？", fixtures)
        self.assertEqual(case["required_aspects"], ["course_topics"])

    def test_catalog_course_runs_the_same_rag_read_flow(self):
        result = answer_question("資料結構會學到哪些內容？", course_id="data-structures")
        self.assertEqual("answered", result["status"])
        self.assertEqual("data-structures", result["tool_use"]["result"]["course"]["course_id"])
        self.assertEqual("nutn-csie-ds-1151", result["retrieval"]["citations"][0]["source_id"])
        self.assertIn("樹", result["answer"])

    def test_rejects_long_question(self):
        with self.assertRaises(ValueError):
            answer_question("課" * 501)


class WebStaticRouteTests(unittest.TestCase):
    def test_source_summary_rejects_cross_site_access(self):
        from urllib.request import Request

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            for headers in (
                {"Host": "evil.example"},
                {"Origin": "https://evil.example"},
                {"Sec-Fetch-Site": "cross-site"},
            ):
                with self.subTest(headers=headers), self.assertRaises(HTTPError) as caught:
                    urlopen(Request(base + "/api/sources", headers=headers))
                self.assertEqual(caught.exception.code, 403)
                self.assertNotIn(b"private_record", caught.exception.read())
            with urlopen(Request(base + "/api/sources", headers={"Origin": base})) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                payload = json.loads(response.read())
                self.assertIn("public_sources", payload)
                self.assertNotIn("records", payload["private_record"])
        finally:
            server.shutdown()
            worker.join()
            server.server_close()

    def test_student_records_route_is_same_origin_only_and_never_cached(self):
        from urllib.request import Request

        private_payload = {
            "status": "imported",
            "captured_at": "2026-10-14T00:00:00+00:00",
            "records": [{"term": "115-1", "title": "Private test course", "credits": 3}],
            "storage": "local_only",
        }
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with patch("nutn_agent.web.student_records_payload", return_value=private_payload):
                for headers in (
                    {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
                    {"Origin": base, "Sec-Fetch-Site": "cross-site"},
                    {"Origin": "https://evil.example", "Sec-Fetch-Site": "same-origin"},
                ):
                    with self.subTest(headers=headers), self.assertRaises(HTTPError) as caught:
                        urlopen(Request(base + "/api/student-records", headers=headers))
                    self.assertEqual(caught.exception.code, 403)
                    self.assertNotIn(b"Private test course", caught.exception.read())
                with urlopen(Request(base + "/api/student-records", headers={
                    "Origin": base,
                    "Sec-Fetch-Site": "same-origin",
                })) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                    self.assertEqual(json.loads(response.read()), private_payload)
        finally:
            server.shutdown()
            worker.join()
            server.server_close()

    def test_known_pages_serve_index_and_other_get_paths_do_not(self):
        with TemporaryDirectory() as temp_dir, patch("nutn_agent.web.FRONTEND_DIST", Path(temp_dir)):
            Path(temp_dir, "index.html").write_text("<html>planner</html>", encoding="utf-8")
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                base = f"http://127.0.0.1:{server.server_address[1]}"
                for path in ("/", "/overview", "/graduation", "/plan", "/courses", "/advisor", "/sources"):
                    with self.subTest(path=path), urlopen(base + path) as response:
                        self.assertEqual(response.status, 200)
                        self.assertIn("text/html", response.headers["Content-Type"])
                        self.assertEqual(response.read(), b"<html>planner</html>")
                for path in ("/assets/missing.js", "/unknown", "/api/unknown", "/mcp"):
                    with self.subTest(path=path), self.assertRaises(HTTPError) as caught:
                        urlopen(base + path)
                    self.assertEqual(caught.exception.code, 404)
                    self.assertNotIn("text/html", caught.exception.headers["Content-Type"])
            finally:
                server.shutdown()
                worker.join()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
