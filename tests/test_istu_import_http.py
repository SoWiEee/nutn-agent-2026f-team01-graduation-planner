"""Private import endpoints never expose credentials or mutate records."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent import istu_import
from nutn_agent.web import app


class ImportHttpTests(unittest.TestCase):
    def test_application_shutdown_cleans_up_import_worker(self):
        with patch("nutn_agent.web.istu_import.manager.shutdown") as shutdown:
            with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100)):
                shutdown.assert_not_called()
            shutdown.assert_called_once_with()

    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}
        self.public = {"id": "opaque", "status": "waiting_verification", "message": "請完成驗證。"}

    def test_start_poll_cancel_and_no_store(self):
        with patch("nutn_agent.web.istu_import.manager.start", return_value=self.public) as start, \
             patch("nutn_agent.web.istu_import.manager.get", return_value=self.public) as get, \
             patch("nutn_agent.web.istu_import.manager.cancel", return_value={**self.public, "status": "cancelled"}) as cancel:
            response = self.client.post("/api/student-records/istu/start", json={}, headers=self.headers)
            self.assertEqual(202, response.status_code)
            self.assertEqual(self.public, response.json())
            self.assertEqual("no-store", response.headers["cache-control"])
            path = "/api/student-records/istu/opaque"
            self.assertEqual(self.public, self.client.get(path, headers=self.headers).json())
            self.assertEqual("cancelled", self.client.delete(path, headers=self.headers).json()["status"])
            start.assert_called_once_with()
            get.assert_called_once_with("opaque")
            cancel.assert_called_once_with("opaque")

    def test_cross_origin_and_remote_requests_never_start_browser(self):
        with patch("nutn_agent.web.istu_import.manager.start") as start:
            for headers in ({"Origin": "https://evil.example", "Sec-Fetch-Site": "same-origin"},
                            {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "cross-site"}):
                response = self.client.post("/api/student-records/istu/start", json={}, headers=headers)
                self.assertEqual(403, response.status_code)
            remote = TestClient(app, base_url="http://127.0.0.1:8765", client=("198.51.100.7", 44000))
            self.assertEqual(403, remote.post("/api/student-records/istu/start", json={}, headers=self.headers).status_code)
            self.assertEqual(403, remote.get("/api/student-records/istu/opaque", headers=self.headers).status_code)
            self.assertEqual(403, remote.delete("/api/student-records/istu/opaque", headers=self.headers).status_code)
            start.assert_not_called()

    def test_rejects_body_credentials_and_non_json(self):
        with patch("nutn_agent.web.istu_import.manager.start") as start:
            response = self.client.post("/api/student-records/istu/start", json={"username": "secret-id"}, headers=self.headers)
            self.assertEqual(400, response.status_code)
            self.assertNotIn("secret-id", response.text)
            response = self.client.post("/api/student-records/istu/start", content="{}", headers=self.headers)
            self.assertEqual(415, response.status_code)
            start.assert_not_called()

    def test_captcha_get_returns_only_existing_png_no_store(self):
        path = "/api/student-records/istu/opaque/captcha"
        image = b"\x89PNG\r\n\x1a\nprivate-challenge"
        with patch("nutn_agent.web.istu_import.manager.captcha", return_value=image) as captcha:
            for _ in range(2):
                response = self.client.get(path, headers=self.headers)
                self.assertEqual(200, response.status_code)
                self.assertEqual(image, response.content)
                self.assertEqual("image/png", response.headers["content-type"])
                self.assertEqual("no-store", response.headers["cache-control"])
            self.assertEqual(2, captcha.call_count)
        with patch("nutn_agent.web.istu_import.manager.captcha", side_effect=istu_import.ImportConflict):
            self.assertEqual(404, self.client.get(path, headers=self.headers).status_code)

    def test_verify_refresh_reject_malformed_stale_duplicate_and_cross_origin(self):
        verify_path = "/api/student-records/istu/opaque/verify"
        refresh_path = "/api/student-records/istu/opaque/refresh"
        with patch("nutn_agent.web.istu_import.manager.verify", return_value=self.public) as verify, \
             patch("nutn_agent.web.istu_import.manager.refresh", return_value=self.public) as refresh:
            response = self.client.post(verify_path, json={"code": "AB12", "challenge_revision": 1}, headers=self.headers)
            self.assertEqual(202, response.status_code)
            self.assertEqual("no-store", response.headers["cache-control"])
            verify.assert_called_once_with("opaque", "AB12", 1)
            self.assertEqual(202, self.client.post(refresh_path, json={}, headers=self.headers).status_code)
            refresh.assert_called_once_with("opaque")
            for payload in ({"code": "AB12"}, {"code": "AB12", "challenge_revision": 1, "password": "secret"}):
                response = self.client.post(verify_path, json=payload, headers=self.headers)
                self.assertEqual(400, response.status_code)
                self.assertNotIn("secret", response.text)
            self.assertEqual(400, self.client.post(refresh_path, json={"code": "AB12"}, headers=self.headers).status_code)
            cross = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}
            for method, path in (("get", "/api/student-records/istu/opaque/captcha"),
                                 ("post", verify_path), ("post", refresh_path)):
                response = (self.client.post(path, json={}, headers=cross) if method == "post"
                            else self.client.get(path, headers=cross))
                self.assertEqual(403, response.status_code)
            verify.assert_called_once()
            refresh.assert_called_once()
        with patch("nutn_agent.web.istu_import.manager.verify", side_effect=istu_import.ImportConflict):
            response = self.client.post(verify_path, json={"code": "AB12", "challenge_revision": 1}, headers=self.headers)
            self.assertEqual(409, response.status_code)
            self.assertNotIn("AB12", response.text)


if __name__ == "__main__":
    unittest.main()
