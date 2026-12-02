import tempfile
import json
import unittest
from pathlib import Path

from nutn_agent.preferences import (clear_preferences, get_preferences, get_saved_preferences,
                                   read_interest, reset_planning_preferences, save_planning_preferences,
                                   save_preferences, update_interest, change_interest)
from nutn_agent.record_manager import RecordConflict


class PreferenceMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Path(self.temp.name) / "preferences.json"
        self.preferences = {
            "entry_year": 112,
            "interest": "偏好實作導向課程",
            "max_credits": 18,
            "term_count": 4,
            "start_term": "115-1",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_preference_memory_survives_reload_update_and_clear(self):
        created = save_preferences(self.preferences, expected_version=0, storage=self.storage)
        self.assertEqual(created["version"], 1)
        self.assertEqual(get_saved_preferences(storage=self.storage), self.preferences)

        updated_values = {**self.preferences, "interest": "偏好圖學與 OpenGL"}
        updated = save_preferences(updated_values, expected_version=1, storage=self.storage)
        self.assertEqual(get_saved_preferences(storage=self.storage), updated_values)

        cleared = clear_preferences(expected_version=updated["version"], storage=self.storage)
        self.assertEqual(cleared["version"], 3)
        self.assertIsNone(get_saved_preferences(storage=self.storage))
        self.assertEqual(get_preferences(storage=self.storage)["interest"], "")

    def test_stale_memory_update_does_not_overwrite_a_newer_preference(self):
        save_preferences(self.preferences, expected_version=0, storage=self.storage)
        with self.assertRaises(RecordConflict):
            save_preferences({**self.preferences, "interest": "過期覆寫"}, expected_version=0, storage=self.storage)
        self.assertEqual(get_saved_preferences(storage=self.storage), self.preferences)

    def test_scoped_interest_correction_and_revocation_are_versioned_and_idempotent(self):
        created = save_preferences({**self.preferences, "interest": "3D 圖學"}, expected_version=0, storage=self.storage)
        corrected = update_interest("資料分析", expected_version=created["version"], storage=self.storage)
        self.assertEqual((corrected["version"], corrected["interest"], corrected["changed"]), (2, "資料分析", True))
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["entry_year"], 112)
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["max_credits"], 18)
        same = update_interest("資料分析", expected_version=2, storage=self.storage)
        self.assertEqual((same["version"], same["changed"]), (2, False))
        revoked = update_interest(None, expected_version=2, storage=self.storage)
        self.assertEqual((revoked["version"], revoked["interest"], revoked["changed"]), (3, None, True))
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "")
        same = update_interest(None, expected_version=3, storage=self.storage)
        self.assertEqual((same["version"], same["changed"]), (3, False))
        with self.assertRaises(RecordConflict):
            update_interest("過期覆寫", expected_version=1, storage=self.storage)
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "")

    def test_planning_preference_changes_preserve_agent_memory_and_reject_interest_writes(self):
        save_preferences({**self.preferences, "interest": ""}, expected_version=0, storage=self.storage)
        created = update_interest("Agent 核准的 3D 圖學", expected_version=1, storage=self.storage)
        planning_values = {key: self.preferences[key] for key in
                           ("entry_year", "max_credits", "term_count", "start_term")}
        with self.assertRaises(ValueError):
            save_planning_preferences({**planning_values, "interest": "未核准的覆寫"},
                                      expected_version=created["version"], storage=self.storage)

        saved = save_planning_preferences(planning_values,
                                          expected_version=created["version"], storage=self.storage)
        self.assertEqual(saved["interest"], "Agent 核准的 3D 圖學")
        self.assertEqual(read_interest(storage=self.storage)["memory"]["version"], saved["version"])

        reset = reset_planning_preferences(expected_version=saved["version"], storage=self.storage)
        self.assertEqual(reset["interest"], "Agent 核准的 3D 圖學")
        self.assertEqual((reset["entry_year"], reset["max_credits"], reset["term_count"],
                          reset["start_term"]), (112, 18, 4, None))
        self.assertEqual(read_interest(storage=self.storage)["memory"]["version"], reset["version"])

    def test_legacy_read_is_stable_and_does_not_migrate(self):
        save_preferences(self.preferences, expected_version=0, storage=self.storage)
        before = self.storage.read_bytes()
        first = read_interest(storage=self.storage)
        second = read_interest(storage=self.storage)
        self.assertEqual(self.storage.read_bytes(), before)
        self.assertEqual(first["interests"], second["interests"])
        self.assertEqual(first["interests"][0]["id"], "legacy")
        historical = json.loads(before)
        historical["interest_memory"] = {"type": "interest", "source": "agent_confirmed",
                                         "owner": "local_user", "version": 1,
                                         "expires_at": None}
        self.storage.write_text(json.dumps(historical, ensure_ascii=False), encoding="utf-8")
        confirmed_bytes = self.storage.read_bytes()
        self.assertEqual(read_interest(storage=self.storage)["interests"][0]["source"],
                         "agent_confirmed")
        self.assertEqual(self.storage.read_bytes(), confirmed_bytes)

    def test_planning_changes_preserve_items_and_full_clear_removes_them(self):
        save_preferences({**self.preferences, "interest": ""}, expected_version=0,
                         storage=self.storage)
        first = change_interest("add", target_id=None, value="圖學", expected_version=1,
                                storage=self.storage)
        second = change_interest("add", target_id=None, value="資料分析",
                                 expected_version=2, storage=self.storage)
        original_items = second["interests"]
        planning = {key: self.preferences[key] for key in
                    ("entry_year", "max_credits", "term_count", "start_term")}
        changed = save_planning_preferences(planning, expected_version=3, storage=self.storage)
        self.assertEqual(changed["interest"], "圖學、資料分析")
        reset_planning_preferences(expected_version=4, storage=self.storage)
        self.assertEqual(read_interest(storage=self.storage)["interests"], original_items)
        with self.assertRaises(ValueError):
            save_preferences({**self.preferences, "interest": "bypass"}, expected_version=5,
                             storage=self.storage)
        with self.assertRaises(RecordConflict):
            change_interest("remove", target_id=original_items[0]["id"], value=None,
                            expected_version=4, storage=self.storage)
        clear_preferences(expected_version=5, storage=self.storage)
        self.assertEqual(read_interest(storage=self.storage)["interests"], [])

    def test_tampered_items_or_aggregate_fail_closed(self):
        save_preferences({**self.preferences, "interest": ""}, expected_version=0,
                         storage=self.storage)
        change_interest("add", target_id=None, value="資料分析", expected_version=1,
                        storage=self.storage)
        data = json.loads(self.storage.read_text(encoding="utf-8"))
        data["preferences"]["interest"] = "不一致"
        self.storage.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(ValueError):
            read_interest(storage=self.storage)


if __name__ == "__main__":
    unittest.main()
