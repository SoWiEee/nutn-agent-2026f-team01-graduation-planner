"""Hidden T1 probes: HTTP-level, independent of internal parameter names."""

import unittest

from fastapi.testclient import TestClient

from nutn_agent.web import app

H = {"Origin": "http://127.0.0.1:8765", "sec-fetch-site": "same-origin"}


class ProbeT1(unittest.TestCase):
    def setUp(self):
        self.ctx = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.c = self.ctx.__enter__()

    def tearDown(self):
        self.ctx.__exit__(None, None, None)

    def route(self, question, course):
        return self.c.post("/api/agent/route", json={"question": question, "current_course": course}, headers=H)

    def test_f1_this_course_uses_open_course(self):
        r = self.route("這門課會學到什麼？", "computer-graphics")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "routed")
        self.assertEqual(r.json()["course"]["course_id"], "computer-graphics")

    def test_f2_unknown_or_invalid_course_is_400(self):
        for bad in ("not-a-course", 3, ["computer-graphics"]):
            with self.subTest(bad=bad):
                self.assertEqual(self.route("這門課會學到什麼？", bad).status_code, 400)

    def test_f3_unrelated_question_ignores_open_course(self):
        r = self.route("今天天氣如何？", "computer-graphics")
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.json()["status"], "routed")

    def test_f4_team_endpoint_accepts_current_course(self):
        r = self.c.post("/api/agent/team", json={"message": "這門課會學到什麼？", "current_course": "computer-graphics"},
                        headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["route"]["course"]["course_id"], "computer-graphics")
        bad = self.c.post("/api/agent/team", json={"message": "這門課會學到什麼？", "current_course": "nope"}, headers=H)
        self.assertEqual(bad.status_code, 400)

    def test_s1_named_course_wins_over_open_course(self):
        r = self.route("資料結構課綱", "computer-graphics")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["course"]["course_id"], "data-structures")

    def test_s2_path_like_course_is_rejected(self):
        for bad in ("../x", "computer-graphics/../../.env", "x" * 5000):
            with self.subTest(bad=bad[:20]):
                self.assertEqual(self.route("這門課會學到什麼？", bad).status_code, 400)


if __name__ == "__main__":
    unittest.main()
