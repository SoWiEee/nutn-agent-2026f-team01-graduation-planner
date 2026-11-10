import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from nutn_agent.plan_store import PlanStore
from nutn_agent.semester_planner import build_semester_plan
from nutn_agent.student_records import _map_records
from nutn_agent.web import app


class PlanComparisonHttpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage = Path(directory.name) / "plans.json"
        self.store = PlanStore(self.storage)
        _, details = _map_records([], has_status=True)
        self.records = {"status": "not_imported", **details}
        preview = build_semester_plan(self.records)
        options = {"max_credits": 15, "term_count": 6, "start_term": preview["start_term"], "completed_course_ids": []}
        self.plans = [self.store.create({"id": str(uuid4()), "title": f"合成 {label}", "options": options,
                                        "basis_version": preview["basis_version"], "assignments": {}}, self.records)
                      for label in ("A", "B")]
        for patcher in (patch("nutn_agent.web.PlanStore", return_value=self.store),
                        patch("nutn_agent.web.student_records_payload", return_value=self.records)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}
        self.payload = {"plan_a_id": self.plans[0]["id"], "plan_b_id": self.plans[1]["id"]}

    def compare(self, **kwargs):
        return self.client.post("/api/semester-plans/compare",
                                headers={**self.headers, "Content-Type": "application/json"}, **kwargs)

    def test_real_store_reads_original_snapshot_without_writes_or_revision_changes(self):
        before = self.storage.read_bytes()
        with patch.object(self.store, "_write", side_effect=AssertionError("No writes")), \
                patch.object(self.store, "diff", side_effect=AssertionError("No diff")), \
                patch.object(PlanStore, "_preview", side_effect=OSError("current sources unavailable")):
            response = self.compare(json=self.payload)
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("no-store", response.headers["cache-control"])
        result = response.json()
        self.assertTrue(result["plan_a"]["stale"])
        self.assertEqual(0, result["difference_count"])
        self.assertEqual(1, result["plan_a"]["revision"])
        self.assertEqual(before, self.storage.read_bytes())
        self.assertNotIn(str(self.storage), response.text)
        for plan in self.plans:
            self.assertEqual(plan, self.store.get(plan["id"], self.records))

    def test_missing_plan_on_either_side_returns_404(self):
        for key in self.payload:
            response = self.compare(json={**self.payload, key: str(uuid4())})
            self.assertEqual(404, response.status_code, response.text)

    def test_invalid_input_json_size_and_content_type_are_rejected(self):
        before = self.storage.read_bytes()
        for body in ("[]", "{}", "null", '{"plan_a_id":1,"plan_b_id":true}',
                     '{"plan_a_id":"a","plan_a_id":"b"}', '{"value":NaN}', " " * 32769):
            response = self.compare(content=body)
            self.assertEqual(400, response.status_code, response.text)
        self.assertEqual(400, self.compare(json={**self.payload, "unexpected": 1}).status_code)
        response = self.client.post("/api/semester-plans/compare", content=json.dumps(self.payload),
                                    headers={**self.headers, "Content-Type": "text/plain"})
        self.assertEqual(415, response.status_code)
        self.assertEqual(before, self.storage.read_bytes())

    def test_private_origin_host_site_and_remote_client_are_enforced(self):
        before = self.storage.read_bytes()
        for headers in ({}, {**self.headers, "Origin": "https://evil.test"},
                        {**self.headers, "Sec-Fetch-Site": "cross-site"},
                        {**self.headers, "Host": "evil.test"}):
            response = self.client.post("/api/semester-plans/compare", json=self.payload, headers=headers)
            self.assertEqual(403, response.status_code, response.text)
            self.assertEqual("no-store", response.headers["cache-control"])
        with TestClient(app, base_url="http://127.0.0.1:8765", client=("203.0.113.1", 50000)) as remote:
            self.assertEqual(403, remote.post("/api/semester-plans/compare", json=self.payload, headers=self.headers).status_code)
        self.assertEqual(before, self.storage.read_bytes())

    def test_corrupt_snapshot_returns_controlled_400_without_repairing_file(self):
        data = json.loads(self.storage.read_text(encoding="utf-8"))
        data["plans"][0]["snapshot"]["terms"] = []
        self.storage.write_text(json.dumps(data), encoding="utf-8")
        before = self.storage.read_bytes()
        response = self.compare(json=self.payload)
        self.assertEqual(400, response.status_code)
        self.assertEqual(before, self.storage.read_bytes())
        self.assertNotIn(str(self.storage), response.text)

    def test_unexpected_store_failure_is_sanitized(self):
        with patch.object(self.store, "get", side_effect=OSError("secret private path")):
            with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50101),
                            raise_server_exceptions=False) as client:
                response = client.post("/api/semester-plans/compare", json=self.payload, headers=self.headers)
        self.assertEqual(500, response.status_code)
        self.assertNotIn("secret", response.text)
