import tempfile
import unittest
from pathlib import Path

from nutn_agent.preferences import clear_preferences, get_preferences, get_saved_preferences, save_preferences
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


if __name__ == "__main__":
    unittest.main()
