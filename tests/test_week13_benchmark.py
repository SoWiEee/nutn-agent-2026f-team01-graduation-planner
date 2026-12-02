"""The public, fixed benchmark artifact is the only report the API may serve."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.benchmark_report import CASE_IDS, BenchmarkUnavailable, load_gemini_report, load_report
from nutn_agent.web import app


class BenchmarkReportTests(unittest.TestCase):
    def setUp(self):
        self.base = "http://127.0.0.1:8765"
        self.client = TestClient(app, base_url=self.base, client=("127.0.0.1", 50131))
        self.client.headers.update({"Sec-Fetch-Site": "same-origin"})
        self.addCleanup(self.client.close)

    def test_bundled_report_is_fixed_synthetic_schema_and_no_store(self):
        expected = load_report()
        response = self.client.get("/api/dev/student-benchmark", headers={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("no-store", response.headers["cache-control"])
        self.assertEqual(expected, response.json())
        self.assertEqual(list(CASE_IDS), [case["id"] for case in expected["cases"]])
        self.assertEqual("LIVE_NOT_RUN", expected["live_status"])
        self.assertEqual("deterministic_in_process", expected["mode"])
        self.assertEqual(4, expected["passed"])

    def test_missing_and_invalid_bundled_report_return_explicit_503(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "week13-student-benchmark.json"
            with patch("nutn_agent.web.load_report", side_effect=lambda: load_report(path)):
                missing = self.client.get("/api/dev/student-benchmark")
                self.assertEqual(503, missing.status_code)
                self.assertEqual("no-store", missing.headers["cache-control"])
                self.assertIn("尚未產生或格式無效", missing.json()["error"])
                path.write_text("{}", encoding="utf-8")
                invalid = self.client.get("/api/dev/student-benchmark")
                self.assertEqual(503, invalid.status_code)
                self.assertNotIn("{}", invalid.text)
                report = load_report()
                report["passed"] = 0
                path.write_text(json.dumps(report), encoding="utf-8")
                self.assertEqual(503, self.client.get("/api/dev/student-benchmark").status_code)
                with self.assertRaises(BenchmarkUnavailable):
                    load_report(path)

    def test_remote_peer_cannot_read_report(self):
        with TestClient(app, base_url=self.base, client=("203.0.113.1", 50132)) as remote:
            response = remote.get("/api/dev/student-benchmark", headers={"Sec-Fetch-Site": "same-origin"})
            self.assertEqual(403, response.status_code)
            self.assertNotIn("cases", response.json())

    def test_live_report_is_separate_and_no_store(self):
        response = self.client.get("/api/dev/gemini-benchmark")
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("no-store", response.headers["cache-control"])
        self.assertEqual(load_gemini_report(), response.json())
        self.assertEqual("gemini_enterprise", response.json()["mode"])
        with patch("nutn_agent.web.load_gemini_report", side_effect=BenchmarkUnavailable):
            self.assertEqual(503, self.client.get("/api/dev/gemini-benchmark").status_code)


if __name__ == "__main__":
    unittest.main()
