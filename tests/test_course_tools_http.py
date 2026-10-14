import json
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from nutn_agent.web import Handler


class CourseToolsHttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.worker = Thread(target=self.server.serve_forever)
        self.worker.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def post(self, path, body, headers=None):
        request = Request(self.base + path, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "Origin": self.base,
            "Sec-Fetch-Site": "same-origin", **(headers or {}),
        })
        with urlopen(request) as response:
            return json.loads(response.read())

    def test_comparison_and_interest_endpoints_return_local_public_evidence(self):
        comparison = self.post("/api/course-comparison", {
            "course_ids": ["computer-graphics", "calculus-i"],
        })
        self.assertEqual(len(comparison["courses"]), 2)
        self.assertEqual(comparison["courses"][0]["rule_mapping"]["status"], "verified")
        self.assertTrue(comparison["courses"][0]["evidence"])

        matches = self.post("/api/interest-matches", {"query": "OpenGL 幾何轉換"})
        self.assertEqual(matches["matches"][0]["course_id"], "computer-graphics")

    def test_invalid_inputs_and_cross_site_requests_are_rejected(self):
        with self.assertRaises(HTTPError) as caught:
            self.post("/api/course-comparison", {"course_ids": ["computer-graphics"]})
        self.assertEqual(caught.exception.code, 400)
        with self.assertRaises(HTTPError) as caught:
            self.post("/api/interest-matches", {"query": "OpenGL"}, {"Origin": "https://evil.example"})
        self.assertEqual(caught.exception.code, 403)

    def test_semester_plan_reads_only_stubbed_local_status_and_returns_conditional_terms(self):
        sample = {
            "status": "imported",
            "source": "iSTU_user_export",
            "progress": {"professional_elective": {"completed_credits": 0}},
            "requirement_checklist": [
                {"code": "NN1001", "title": "微積分(一)", "credits": 3, "category": "professional_required", "status": "no_matching_record"},
            ],
            "unresolved_requirements": [],
        }
        with patch("nutn_agent.web.student_records_payload", return_value=sample):
            result = self.post("/api/semester-plan", {"max_credits": 15, "term_count": 2})
        self.assertEqual(result["status"], "conditional_preview")
        self.assertEqual(result["start_term"], "115-2")
        self.assertEqual(len(result["terms"]), 2)


if __name__ == "__main__":
    unittest.main()
