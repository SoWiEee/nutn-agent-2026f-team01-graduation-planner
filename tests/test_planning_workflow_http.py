import json
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from nutn_agent.web import Handler


class PlanningHttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.worker = Thread(target=self.server.serve_forever)
        self.worker.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def post(self, body, headers=None):
        request = Request(self.base + "/api/planning-workflow", data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", "Origin": self.base, **(headers or {})})
        with urlopen(request) as response:
            return json.loads(response.read())

    def test_pause_resume_through_same_http_entrypoint(self):
        for executor in ("manual", "langgraph"):
            paused = self.post({"question": "幫我規劃候選課程", "executor": executor})
            self.assertEqual(paused["status"], "needs_input")
            complete = self.post({"session_id": paused["session_id"], "supplements": {
                "entry_year": 112, "completed_course_ids": [], "max_credits": 6,
            }})
            self.assertEqual(complete["status"], "completed")
            self.assertLessEqual(complete["result"]["total_credits"], 6)
            self.assertEqual(complete["orchestration"]["model_requests"], 0)
            self.assertEqual(complete["orchestration"]["executor"], executor)

    def test_invalid_and_cross_site_requests_do_not_start_workflow(self):
        with self.assertRaises(HTTPError) as caught:
            self.post({"question": "規劃課程", "executor": "invalid"})
        self.assertEqual(caught.exception.code, 400)
        for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Host": "evil.example"}):
            with self.subTest(headers=headers), self.assertRaises(HTTPError) as caught:
                self.post({"question": "規劃課程"}, headers)
            self.assertEqual(caught.exception.code, 403)
