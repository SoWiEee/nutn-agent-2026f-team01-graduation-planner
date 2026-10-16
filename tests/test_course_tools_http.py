import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from nutn_agent.web import app


class CourseToolsHttpTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))

    def tearDown(self):
        self.client.close()

    def post(self, path, body, headers=None):
        return self.client.post(path, json=body, headers={
            "Origin": str(self.client.base_url).rstrip("/"), "Sec-Fetch-Site": "same-origin",
            **(headers or {}),
        })

    def test_comparison_and_interest_endpoints_return_local_public_evidence(self):
        comparison = self.post("/api/course-comparison", {
            "course_ids": ["computer-graphics", "calculus-i"],
        }).json()
        self.assertEqual(len(comparison["courses"]), 2)
        self.assertEqual(comparison["courses"][0]["rule_mapping"]["status"], "verified")
        self.assertTrue(comparison["courses"][0]["evidence"])

        matches = self.post("/api/interest-matches", {"query": "OpenGL 幾何轉換"}).json()
        self.assertEqual(matches["matches"][0]["course_id"], "computer-graphics")

    def test_invalid_inputs_and_cross_site_requests_are_rejected(self):
        response = self.post("/api/course-comparison", {"course_ids": ["computer-graphics"]})
        self.assertEqual(response.status_code, 400)
        response = self.post("/api/interest-matches", {"query": "OpenGL"}, {"Origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)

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
            result = self.post("/api/semester-plan", {"max_credits": 15, "term_count": 2}).json()
        self.assertEqual(result["status"], "conditional_preview")
        self.assertEqual(result["start_term"], "115-2")
        self.assertEqual(len(result["terms"]), 2)


if __name__ == "__main__":
    unittest.main()
