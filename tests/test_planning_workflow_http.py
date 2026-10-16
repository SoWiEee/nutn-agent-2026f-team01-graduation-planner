import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

import nutn_agent.planning_workflow as workflow
from nutn_agent.web import app


class PlanningHttpTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.records = patch("nutn_agent.planning_workflow.student_records_payload", return_value={"status": "not_imported", "requirement_checklist": []})
        self.records.start()
        self.addCleanup(self.records.stop)
        saved_preferences = patch.object(workflow, "get_saved_preferences", return_value=None)
        saved_preferences.start()
        self.addCleanup(saved_preferences.stop)

    def tearDown(self):
        self.client.close()

    def post(self, body, headers=None):
        return self.client.post("/api/planning-workflow", json=body, headers={
            "Origin": str(self.client.base_url).rstrip("/"), **(headers or {})
        })

    def test_pause_resume_through_same_http_entrypoint(self):
        for executor in ("manual", "langgraph"):
            paused = self.post({"question": "幫我規劃候選課程", "executor": executor}).json()
            self.assertEqual(paused["status"], "needs_input")
            complete = self.post({"session_id": paused["session_id"], "supplements": {
                "entry_year": 112, "completed_course_ids": [], "max_credits": 6,
            }}).json()
            self.assertEqual(complete["status"], "completed")
            self.assertLessEqual(complete["result"]["total_credits"], 6)
            self.assertEqual(complete["orchestration"]["model_requests"], 0)
            self.assertEqual(complete["orchestration"]["executor"], executor)

    def test_invalid_and_cross_site_requests_do_not_start_workflow(self):
        response = self.post({"question": "規劃課程", "executor": "invalid"})
        self.assertEqual(response.status_code, 400)
        for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Host": "evil.example"}):
            with self.subTest(headers=headers):
                response = self.post({"question": "規劃課程"}, headers)
                self.assertEqual(response.status_code, 403)
