import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from typing import Any

from nutn_agent.plan_store import PlanConflict, PlanNotFound, PlanStore
from nutn_agent.semester_planner import build_semester_plan


class PlanStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.storage = Path(self.directory.name) / "private" / "semester_plans.json"
        self.store = PlanStore(self.storage)
        self.records: dict = {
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
        self.options: dict[str, Any] = {"max_credits": 15, "term_count": 4, "start_term": None,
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
        self.assertEqual(changed, self.store.get(first["id"], self.records))
        with self.assertRaises(PlanConflict):
            self.store.create({**self.payload, "title": "不同規劃"}, self.records)
        with self.assertRaises(PlanConflict):
            self.store.update(first["id"], {**update, "title": "不同規劃"}, self.records)
        self.store.delete(first["id"])
        with self.assertRaises(PlanNotFound):
            self.store.get(first["id"], self.records)

    def test_a_plan_with_an_already_passed_choice_can_be_read_back(self):
        first = self.store.create(self.payload, self.records)
        options: dict[str, Any] = {**self.options, "selected_course_ids": ["discrete-mathematics"]}
        records = copy.deepcopy(self.records)
        records["requirement_checklist"].append({"code": "NN1010", "title": "離散數學", "credits": 3,
                                                 "category": "professional_required", "status": "reported_passed"})
        preview = build_semester_plan(records, history=self.history, **options)
        self.assertEqual(["discrete-mathematics"], list(preview["excluded_reasons"]))
        second = self.store.create({**self.payload, "id": str(uuid4()), "options": options,
                                    "basis_version": preview["basis_version"]}, records)
        self.assertEqual(second, self.store.get(second["id"], records))
        self.assertEqual({first["id"], second["id"]}, {item["id"] for item in self.store.list(records)})

    def test_every_kind_of_course_in_progress_can_still_be_saved(self):
        for index, category in enumerate(("professional_required", "professional_elective", "college_core",
                                          "general_education_core", "free_elective")):
            for status in ("in_progress", "awaiting_confirmation"):
                with self.subTest(category=category, status=status):
                    records = copy.deepcopy(self.records)
                    records["requirement_checklist"].append({"code": None, "title": f"課程{index}", "credits": 3,
                                                             "category": category, "status": status})
                    preview = build_semester_plan(records, history=self.history, **self.options)
                    saved = self.store.create({**self.payload, "id": str(uuid4()),
                                               "basis_version": preview["basis_version"]}, records)
                    self.assertEqual(saved, self.store.get(saved["id"], records))

    def test_a_plan_that_could_not_be_read_back_is_never_written(self):
        self.store.create(self.payload, self.records)
        before = self.storage.read_bytes()
        broken = {**build_semester_plan(self.records, history=self.history, **self.options), "surprise": 1}
        with patch.object(PlanStore, "_preview", return_value=broken), self.assertRaisesRegex(ValueError, "保存前檢查"):
            self.store.create({**self.payload, "id": str(uuid4())}, self.records)
        self.assertEqual(before, self.storage.read_bytes())

    def test_learning_goal_persists_without_becoming_a_rule_or_memory(self):
        payload = {**self.payload, "learning_goal": "先嘗試圖學\n保留專題時間"}
        first = self.store.create(payload, self.records)
        self.assertEqual(payload["learning_goal"], PlanStore(self.storage).get(first["id"], self.records)["learning_goal"])
        self.assertEqual(first, self.store.create(payload, self.records))
        self.assertEqual(self.preview["basis_version"], first["basis_version"])
        with self.assertRaises(PlanConflict):
            self.store.create({**payload, "learning_goal": "改為資訊安全"}, self.records)
        update = {"expected_revision": 1, "basis_version": first["basis_version"],
                  "title": first["title"], "assignments": {}, "learning_goal": "比較圖學與資安後再決定"}
        changed = self.store.update(first["id"], update, self.records)
        self.assertEqual(2, changed["revision"])
        self.assertEqual(update["learning_goal"], changed["learning_goal"])
        self.assertEqual(changed, self.store.update(first["id"], update, self.records))
        self.assertEqual(changed["learning_goal"], self.store.diff(first["id"], self.records)["original"]["learning_goal"])
        preserved = self.store.update(first["id"], {"expected_revision": 2,
            "basis_version": first["basis_version"], "title": "更新名稱", "assignments": {}}, self.records)
        self.assertEqual(changed["learning_goal"], preserved["learning_goal"])

    def test_confirmed_priority_policy_is_saved_in_options_and_snapshot(self):
        preview = build_semester_plan(self.records, history=self.history, max_credits=15,
                                      term_count=4, priority_policy="selected_first")
        payload = {**self.payload, "options": {**self.options, "priority_policy": "selected_first"},
                   "basis_version": preview["basis_version"]}
        saved = self.store.create(payload, self.records)
        loaded = PlanStore(self.storage).get(saved["id"], self.records)
        self.assertEqual("selected_first", loaded["options"]["priority_policy"])
        self.assertEqual("selected_first", loaded["snapshot"]["priority_policy"])
        self.assertFalse(loaded["stale"])

    def test_malformed_priority_types_fail_before_writing_and_legacy_default_survives(self):
        for invalid in (None, [], {}, 1, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.store.create({**self.payload,
                                   "options": {**self.options, "priority_policy": invalid}}, self.records)
            self.assertFalse(self.storage.exists())
        saved = self.store.create(self.payload, self.records)
        loaded = PlanStore(self.storage).get(saved["id"], self.records)
        self.assertNotIn("priority_policy", loaded["options"])
        self.assertNotIn("priority_policy", loaded["snapshot"])

    def test_legacy_plan_without_goal_loads_and_invalid_goal_never_writes(self):
        first = self.store.create(self.payload, self.records)
        data = json.loads(self.storage.read_text(encoding="utf-8"))
        data["plans"][0].pop("learning_goal")
        data["plans"][0]["request"].pop("learning_goal")
        self.storage.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual("", self.store.get(first["id"], self.records)["learning_goal"])
        self.assertEqual("", self.store.create(self.payload, self.records)["learning_goal"])
        original = self.storage.read_bytes()
        for goal in (None, 5, "x" * 501, "控制\x00字元", " leading space"):
            with self.subTest(goal=goal), self.assertRaises(ValueError):
                self.store.update(first["id"], {"expected_revision": 1,
                    "basis_version": first["basis_version"], "title": first["title"],
                    "assignments": {}, "learning_goal": goal}, self.records)
            self.assertEqual(original, self.storage.read_bytes())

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
        self.assertTrue(self.store.get(first["id"], changed_records)["stale"])
        self.store.delete(first["id"])

    def test_saved_snapshot_remains_exportable_when_sources_unavailable(self):
        first = self.store.create(self.payload, self.records)
        with patch.object(PlanStore, "_preview", side_effect=OSError("source unavailable")):
            self.assertTrue(self.store.get(first["id"], self.records)["stale"])
            self.assertEqual(first["snapshot"], self.store.get(first["id"], self.records)["snapshot"])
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

    def test_rejects_corrupt_saved_snapshot_without_overwrite(self):
        first = self.store.create(self.payload, self.records)
        original = json.loads(self.storage.read_text(encoding="utf-8"))
        corruptions = {
            "empty snapshot": lambda item: item.update(snapshot={}),
            "missing terms": lambda item: item["snapshot"].pop("terms"),
            "wrong term": lambda item: item["snapshot"]["terms"][1].update(term="119-1"),
            "courses object": lambda item: item["snapshot"]["terms"][1].update(courses={}),
            "credit mismatch": lambda item: item["snapshot"]["terms"][1].update(total_credits=4),
            "bad course credits": lambda item: item["snapshot"]["terms"][1]["courses"][0].update(credits=-1),
            "bad source URL": lambda item: item["snapshot"]["history_source"].update(url="javascript:alert(1)"),
            "bad offering URL": lambda item: item["snapshot"]["terms"][1]["courses"][0]["offerings"][0].update(detail_url="javascript:alert(1)"),
            "bad eligible seasons": lambda item: item["snapshot"]["terms"][1]["courses"][0].update(eligible_semesters={}),
            "assignment mismatch": lambda item: item.update(assignments={self.key: None}),
        }
        for name, corrupt in corruptions.items():
            with self.subTest(name=name):
                stored = copy.deepcopy(original)
                corrupt(stored["plans"][0])
                self.storage.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
                before = self.storage.read_bytes()
                with self.assertRaisesRegex(ValueError, "未覆寫原檔"):
                    self.store.get(first["id"], self.records)
                with self.assertRaisesRegex(ValueError, "未覆寫原檔"):
                    self.store.update(first["id"], {"expected_revision": 1,
                        "basis_version": first["basis_version"], "title": "調整", "assignments": {}}, self.records)
                self.assertEqual(before, self.storage.read_bytes())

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
