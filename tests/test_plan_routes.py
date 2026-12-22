import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from nutn_agent.plan_comparison import compare_stored_plans
from nutn_agent.plan_store import PlanStore
from nutn_agent.semester_planner import build_semester_plan
from nutn_agent.student_records import _map_records
from nutn_agent.web import app


class PlanRouteTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        _, details = _map_records([], has_status=True)
        self.records = {"status": "not_imported", **details}
        self.storage = Path(self.directory.name) / "plans.json"
        self.store_patch = patch("nutn_agent.web.PlanStore", side_effect=lambda: PlanStore(self.storage))
        self.record_patch = patch("nutn_agent.web.student_records_payload", return_value=self.records)
        self.store_patch.start()
        self.record_patch.start()
        self.addCleanup(self.store_patch.stop)
        self.addCleanup(self.record_patch.stop)
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}
        self.preview = build_semester_plan(self.records)
        self.payload = {"id": str(uuid4()), "title": "測試計畫", "basis_version": self.preview["basis_version"],
                        "options": {"max_credits": 15, "term_count": 6, "start_term": self.preview["start_term"], "completed_course_ids": []},
                        "assignments": {}}

    def test_create_reload_update_export_delete(self):
        response = self.client.post("/api/semester-plans", json=self.payload, headers=self.headers)
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("no-store", response.headers["cache-control"])
        saved = response.json()
        path = f"/api/semester-plans/{saved['id']}"
        self.assertEqual(saved, self.client.get(path, headers=self.headers).json())
        self.assertEqual(1, len(self.client.get("/api/semester-plans", headers=self.headers).json()["plans"]))
        self.assertEqual(saved, self.client.post("/api/semester-plans", json=self.payload, headers=self.headers).json())
        update = {"title": "調整後計畫", "basis_version": saved["basis_version"], "expected_revision": 1, "assignments": {}}
        changed = self.client.put(path, json=update, headers=self.headers)
        self.assertEqual(200, changed.status_code, changed.text)
        self.assertEqual(2, changed.json()["revision"])
        self.assertEqual(changed.json(), self.client.get(path + "/export", headers=self.headers).json())
        self.assertEqual(204, self.client.delete(path, headers=self.headers).status_code)
        self.assertEqual(404, self.client.get(path, headers=self.headers).status_code)

    def test_reject_remote_forged_headers_and_cross_origin(self):
        with TestClient(app, base_url="http://127.0.0.1:8765", client=("203.0.113.1", 50000)) as remote:
            self.assertEqual(403, remote.get("/api/semester-plans", headers=self.headers).status_code)
            self.assertEqual(403, remote.post("/api/planning-workflow", json={"question": "規劃課程"}, headers=self.headers).status_code)
        for headers in ({}, {**self.headers, "Origin": "https://example.test"}, {**self.headers, "Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(403, self.client.get("/api/semester-plans", headers=headers).status_code)

    def test_strict_json_and_stale_write_leave_store_untouched(self):
        for body in ('{"title":"a","title":"b"}', '{"value":NaN}', '[]', ' ' * 32769):
            response = self.client.post("/api/semester-plans", content=body, headers={**self.headers, "Content-Type": "application/json"})
            self.assertEqual(400, response.status_code, response.text)
        response = self.client.post("/api/semester-plans", json={**self.payload, "basis_version": "0" * 64}, headers=self.headers)
        self.assertEqual(409, response.status_code)
        self.assertFalse(self.storage.exists())

    def test_corrupt_snapshot_is_controlled_error_without_overwrite(self):
        self.client.post("/api/semester-plans", json=self.payload, headers=self.headers)
        stored = json.loads(self.storage.read_text(encoding="utf-8"))
        stored["plans"][0]["snapshot"] = {}
        self.storage.write_text(json.dumps(stored), encoding="utf-8")
        before = self.storage.read_bytes()
        response = self.client.get(f"/api/semester-plans/{self.payload['id']}", headers=self.headers)
        self.assertEqual(400, response.status_code)
        self.assertIn("未覆寫原檔", response.json()["error"])
        self.assertEqual(before, self.storage.read_bytes())
        self.assertNotIn(str(self.storage), response.text)

    def test_error_details_for_not_found_and_conflict(self):
        missing = str(uuid4())
        path = f"/api/semester-plans/{missing}"
        c, h = self.client, self.headers
        for response in (c.get(path, headers=h), c.get(path + "/export", headers=h), c.get(path + "/diff", headers=h),
                         c.put(path, json={"title": "x", "basis_version": "0" * 64, "expected_revision": 1, "assignments": {}}, headers=h),
                         c.delete(path, headers=h)):
            self.assertEqual((404, {"error": "找不到這份計畫。"}), (response.status_code, response.json()))
        response = c.post("/api/semester-plans/compare", json={"plan_a_id": missing, "plan_b_id": str(uuid4())}, headers=h)
        self.assertEqual((404, {"error": "找不到要比較的計畫。"}), (response.status_code, response.json()))
        response = c.post("/api/semester-plans", json={**self.payload, "basis_version": "0" * 64}, headers=h)
        self.assertEqual((409, {"error": "規劃依據已變更，請重新產生候選計畫。"}), (response.status_code, response.json()))
        saved = c.post("/api/semester-plans", json=self.payload, headers=h).json()
        stale = {"title": "x", "basis_version": saved["basis_version"], "expected_revision": 9, "assignments": {}}
        response = c.put(f"/api/semester-plans/{saved['id']}", json=stale, headers=h)
        self.assertEqual((409, {"error": "規劃已被其他更新修改，請重新載入。"}), (response.status_code, response.json()))

    def test_store_compare_and_request_builder(self):
        from nutn_agent.semester_planner import build_semester_plan_from_request
        store = PlanStore(self.storage)
        saved = store.create(self.payload, self.records)
        self.assertIsInstance(compare_stored_plans(store, saved["id"], saved["id"], self.records), dict)
        with self.assertRaisesRegex(LookupError, "找不到要比較的計畫。"):
            compare_stored_plans(store, saved["id"], str(uuid4()), self.records)
        self.assertEqual(self.preview, build_semester_plan_from_request(self.records, {}))
        with self.assertRaisesRegex(ValueError, "規劃參數包含不支援的欄位。"):
            build_semester_plan_from_request(self.records, {"x": 1})


if __name__ == "__main__":
    unittest.main()
