import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.web import app


class AdvisorChatHttpTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}

    def test_only_exact_local_payload_reaches_advisor(self):
        result = {"status": "answered", "session_id": "synthetic", "answer": "先談談你的經驗。"}
        with patch("nutn_agent.web.advisor_chat.reply", return_value=result) as reply:
            response = self.client.post("/api/advisor/chat", json={"message": "想探索方向"}, headers=self.headers)
            self.assertEqual(200, response.status_code)
            self.assertEqual(result, response.json())
            self.assertEqual("no-store", response.headers["cache-control"])
            reply.assert_called_once_with("想探索方向", None, gemini_enabled=False)

    def test_private_fields_and_cross_origin_never_reach_model(self):
        with patch("nutn_agent.web.advisor_chat.reply") as reply:
            response = self.client.post("/api/advisor/chat", json={"message": "想探索", "student_records": []}, headers=self.headers)
            self.assertEqual(400, response.status_code)
            response = self.client.post("/api/advisor/chat", json={"message": "想探索"}, headers={"Origin": "https://other.example", "Sec-Fetch-Site": "cross-site"})
            self.assertEqual(403, response.status_code)
            remote = TestClient(app, base_url="http://127.0.0.1:8765", client=("198.51.100.7", 44000))
            self.addCleanup(remote.close)
            self.assertEqual(403, remote.post("/api/advisor/chat", json={"message": "想探索"}, headers=self.headers).status_code)
            reply.assert_not_called()


if __name__ == "__main__":
    unittest.main()
