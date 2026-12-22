"""User-facing Week 4 web answers and evidence gate."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient

from nutn_agent.web import app, answer_question, classify_question, load_data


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
        assert case is not None
        self.assertEqual(case["required_aspects"], ["course_topics"])

    def test_exam_is_assessment_and_prerequisite_paraphrases_route(self):
        _, _, fixtures = load_data()
        case = classify_question("資料結構的小考作業、期中考與期末考各占多少？", fixtures)
        assert case is not None
        self.assertEqual(["assessment"], case["required_aspects"])
        case = classify_question("資料結構的先修課程與主要單元是什麼？", fixtures)
        assert case is not None
        self.assertEqual({"prerequisites", "course_topics"}, set(case["required_aspects"]))

    def test_catalog_course_runs_the_same_rag_read_flow(self):
        result = answer_question("資料結構會學到哪些內容？", course_id="data-structures")
        self.assertEqual("answered", result["status"])
        self.assertEqual("data-structures", result["tool_use"]["result"]["course"]["course_id"])
        self.assertEqual("nutn-csie-ds-1151", result["retrieval"]["citations"][0]["source_id"])
        self.assertIn("第 1 週 Data Structures Introduction", result["answer"])
        self.assertIn("Trees", result["answer"])

    def test_rejects_long_question(self):
        with self.assertRaises(ValueError):
            answer_question("課" * 501)


class WebStaticRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))

    def tearDown(self):
        self.client.close()

    def test_fastapi_keeps_security_headers_and_json_body_limits(self):
        base = str(self.client.base_url).rstrip("/")
        response = self.client.get("/api/sources", headers={"Origin": base})
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])

        response = self.client.post("/api/ask", content=b"{}", headers={"Origin": base})
        self.assertEqual(response.status_code, 415)
        response = self.client.post("/api/ask", content=b" " * 4097, headers={
            "Origin": base,
            "Content-Type": "application/json",
        })
        self.assertEqual(response.status_code, 400)

    def test_source_summary_rejects_cross_site_access(self):
        base = str(self.client.base_url).rstrip("/")
        for headers in (
            {"Host": "evil.example"},
            {"Origin": "https://evil.example"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            with self.subTest(headers=headers):
                response = self.client.get("/api/sources", headers=headers)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("private_record", response.content.decode())
        response = self.client.get("/api/sources", headers={"Origin": base})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        payload = response.json()
        self.assertIn("public_sources", payload)
        self.assertNotIn("records", payload["private_record"])

    def test_student_records_route_is_same_origin_only_and_never_cached(self):
        private_payload = {
            "status": "imported",
            "captured_at": "2026-10-14T00:00:00+00:00",
            "records": [{"term": "115-1", "title": "Private test course", "credits": 3}],
            "storage": "local_only",
        }
        base = str(self.client.base_url).rstrip("/")
        with patch("nutn_agent.web.student_records_payload", return_value=private_payload):
            with TestClient(app, base_url=base, client=("203.0.113.1", 50000)) as remote:
                response = remote.get("/api/student-records", headers={
                    "Origin": base,
                    "Sec-Fetch-Site": "same-origin",
                })
                self.assertEqual(response.status_code, 403)
                self.assertNotIn(b"Private test course", response.content)
            for headers in (
                {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
                {"Origin": base, "Sec-Fetch-Site": "cross-site"},
                {"Origin": "https://evil.example", "Sec-Fetch-Site": "same-origin"},
            ):
                with self.subTest(headers=headers):
                    response = self.client.get("/api/student-records", headers=headers)
                    self.assertEqual(response.status_code, 403)
                    self.assertNotIn(b"Private test course", response.content)
            response = self.client.get("/api/student-records", headers={
                "Origin": base,
                "Sec-Fetch-Site": "same-origin",
            })
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.json(), private_payload)

    def test_known_pages_serve_index_and_other_get_paths_do_not(self):
        with TemporaryDirectory() as temp_dir, patch("nutn_agent.web.FRONTEND_DIST", Path(temp_dir)):
            Path(temp_dir, "index.html").write_text("<html>planner</html>", encoding="utf-8")
            for path in ("/", "/overview", "/graduation", "/plan", "/courses", "/advisor", "/sources"):
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("text/html", response.headers["Content-Type"])
                    self.assertEqual(response.headers["Cache-Control"], "no-cache")
                    self.assertEqual(response.content, b"<html>planner</html>")
            for path in ("/assets/missing.js", "/unknown", "/api/unknown", "/mcp"):
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn("text/html", response.headers["Content-Type"])

    def test_static_compression_font_revalidation_and_private_no_store(self):
        with TemporaryDirectory() as temp_dir, patch("nutn_agent.web.FRONTEND_DIST", Path(temp_dir)):
            root = Path(temp_dir)
            (root / "assets").mkdir()
            (root / "fonts").mkdir()
            static_files = {
                "/assets/index-test.js": b"export const course = 'graphics';\n" * 200,
                "/assets/index-test.css": b".course { color: #123456; }\n" * 200,
            }
            for path, content in static_files.items():
                (root / path.lstrip("/")).write_bytes(content)
                response = self.client.get(path, headers={"Accept-Encoding": "gzip"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.content, content)
                self.assertEqual(response.headers["Content-Encoding"], "gzip")
                self.assertIn("Accept-Encoding", response.headers["Vary"])
                self.assertEqual(response.headers["Cache-Control"], "public, max-age=31536000, immutable")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

            (root / "fonts" / "inter-variable.woff2").write_bytes(b"wOF2" + b"x" * 2048)
            font = self.client.get("/fonts/inter-variable.woff2", headers={"Accept-Encoding": "gzip"})
            self.assertEqual(font.status_code, 200)
            self.assertEqual(font.headers["Cache-Control"], "public, max-age=86400, must-revalidate")
            self.assertNotIn("immutable", font.headers["Cache-Control"])
            self.assertNotIn("Content-Encoding", font.headers)
            self.assertIn("ETag", font.headers)
            revalidated = self.client.get("/fonts/inter-variable.woff2", headers={
                "If-None-Match": font.headers["ETag"],
            })
            self.assertEqual(revalidated.status_code, 304)
            self.assertEqual(revalidated.content, b"")
            self.assertEqual(revalidated.headers["ETag"], font.headers["ETag"])
            self.assertEqual(revalidated.headers["Cache-Control"], font.headers["Cache-Control"])
            self.assertEqual(revalidated.headers["X-Content-Type-Options"], "nosniff")

            with patch("nutn_agent.web.student_records_payload", return_value={
                "status": "imported", "records": [{"title": "Private test course", "note": "x" * 2000}],
            }):
                private = self.client.get("/api/student-records", headers={
                    "Origin": str(self.client.base_url).rstrip("/"),
                    "Sec-Fetch-Site": "same-origin",
                    "Accept-Encoding": "gzip",
                })
            self.assertEqual(private.status_code, 200)
            self.assertEqual(private.headers["Content-Encoding"], "gzip")
            self.assertEqual(private.headers["Cache-Control"], "no-store")
            self.assertEqual(private.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(private.json()["records"][0]["title"], "Private test course")


if __name__ == "__main__":
    unittest.main()
