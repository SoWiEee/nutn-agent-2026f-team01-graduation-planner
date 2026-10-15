import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from nutn_agent.plan_store import PlanConflict, PlanNotFound, PlanStore
from nutn_agent.semester_planner import build_semester_plan


class PlanStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.storage = Path(self.directory.name) / "private" / "semester_plans.json"
        self.store = PlanStore(self.storage)
        self.records = {
            "status": "imported", "source": "iSTU_user_export", "captured_at": "2026-10-15T00:00:00+00:00",
            "summary": {"record_count": 1},
            "progress": {"professional_elective": {"completed_credits": 0}},
            "requirement_checklist": [
                {"code": "NN1001", "title": "微積分(一)", "credits": 3,
                 "category": "professional_required", "status": "no_matching_record"},
            ],
            "unresolved_requirements": [],
        }
        self.history = {"source": {"title": "Public history", "url": "https://example.test/history"},
                        "covered_terms": ["115-1"],
                        "offerings": [{"term": "115-1", "course_code": "159001", "title": "微積分(一)",
                                       "credits": 3, "detail_url": "https://example.test/course"}]}
        real_build = build_semester_plan
        self.mock_build = patch("nutn_agent.plan_store.build_semester_plan",
                                side_effect=lambda records, **options: real_build(records, history=self.history, **options))
        self.mock_build.start()
        self.addCleanup(self.mock_build.stop)
        self.options = {"max_credits": 15, "term_count": 4, "start_term": None,
                        "completed_course_ids": []}
        self.preview = build_semester_plan(self.records, history=self.history,
                                           max_credits=15, term_count=4)
        self.key = "professional_required:NN1001"
        self.payload = {"id": str(uuid4()), "title": "我的規劃", "options": self.options,
                        "basis_version": self.preview["basis_version"], "assignments": {}}

    def test_create_reload_update_retry_export_and_delete(self):
        first = self.store.create(self.payload, self.records)
        self.assertEqual(1, first["revision"])
        self.assertFalse(first["stale"])
        self.assertEqual(first, PlanStore(self.storage).create(self.payload, self.records))
        self.assertEqual(first, PlanStore(self.storage).get(first["id"], self.records))
        self.assertEqual([first["id"]], [item["id"] for item in self.store.list(self.records)])
        update = {"expected_revision": 1, "basis_version": first["basis_version"],
                  "title": "調整規劃", "assignments": {self.key: None}}
        changed = self.store.update(first["id"], update, self.records)
        self.assertEqual(2, changed["revision"])
        self.assertEqual([], changed["snapshot"]["terms"][1]["courses"])
        self.assertEqual(changed, PlanStore(self.storage).update(first["id"], update, self.records))
        self.assertEqual(changed, self.store.export(first["id"], self.records))
        with self.assertRaises(PlanConflict):
            self.store.create({**self.payload, "title": "不同規劃"}, self.records)
        with self.assertRaises(PlanConflict):
            self.store.update(first["id"], {**update, "title": "不同規劃"}, self.records)
        self.store.delete(first["id"])
        with self.assertRaises(PlanNotFound):
            self.store.get(first["id"], self.records)

    def test_stale_plan_remains_readable_but_cannot_be_updated(self):
        first = self.store.create(self.payload, self.records)
        changed_records = {**self.records, "requirement_checklist": [
            {**self.records["requirement_checklist"][0], "status": "reported_passed"}]}
        loaded = PlanStore(self.storage).get(first["id"], changed_records)
        self.assertTrue(loaded["stale"])
        self.assertEqual(first["snapshot"], loaded["snapshot"])
        with self.assertRaises(PlanConflict):
            self.store.update(first["id"], {"expected_revision": 1,
                "basis_version": first["basis_version"], "title": "調整", "assignments": {}}, changed_records)
        self.assertTrue(self.store.export(first["id"], changed_records)["stale"])
        self.store.delete(first["id"])

    def test_saved_snapshot_remains_exportable_when_sources_unavailable(self):
        first = self.store.create(self.payload, self.records)
        with patch.object(PlanStore, "_preview", side_effect=OSError("source unavailable")):
            self.assertTrue(self.store.get(first["id"], self.records)["stale"])
            self.assertEqual(first["snapshot"], self.store.export(first["id"], self.records)["snapshot"])
            self.assertTrue(self.store.list(self.records)[0]["stale"])
            with self.assertRaises(PlanConflict):
                self.store.update(first["id"], {"expected_revision": 1,
                    "basis_version": first["basis_version"], "title": "調整", "assignments": {}}, self.records)

    def test_rejects_tampered_facts_assignments_and_invalid_payloads_without_write(self):
        bad = [
            {**self.payload, "extra": 1},
            {**self.payload, "options": {**self.options, "max_credits": True}},
            {**self.payload, "basis_version": "0" * 64},
            {**self.payload, "assignments": {"invented:key": "116-1"}},
            {**self.payload, "assignments": {self.key: "116-2"}},
            {**self.payload, "assignments": {self.key: "119-1"}},
        ]
        for payload in bad:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.store.create(payload, self.records)
            self.assertFalse(self.storage.exists())

    def test_symlink_and_capacity_guard_preserve_existing_data(self):
        first = self.store.create(self.payload, self.records)
        before = self.storage.read_bytes()
        with patch("nutn_agent.plan_store.MAX_BYTES", 100):
            with self.assertRaises(ValueError):
                self.store.create({**self.payload, "id": str(uuid4())}, self.records)
        self.assertEqual(before, self.storage.read_bytes())
        link = self.storage.with_name("linked.json")
        try:
            link.symlink_to(self.storage)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable on this host")
        with self.assertRaises(ValueError):
            PlanStore(link).list(self.records)
        with self.assertRaises(ValueError):
            PlanStore(link).create({**self.payload, "id": str(uuid4())}, self.records)
        self.assertEqual(before, self.storage.read_bytes())


if __name__ == "__main__":
    unittest.main()
