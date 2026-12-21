"""Students can say how a course counts when the rules cannot place it."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from nutn_agent import record_manager
from nutn_agent.student_records import _map_records


def row(title, credits, category=None, status="passed"):
    return {"term": "113-1", "title": title, "credits": credits, "status": status, "category": category}


class RecordCategoryTests(unittest.TestCase):
    def test_category_is_stored_kept_on_reimport_and_cleared(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory) / "managed_records.json"
            data = json.dumps({"records": [
                {"term": "113-1", "course_code": "GE0001", "title": "氣象與生活", "credits": 2, "status": "passed"},
            ]}, ensure_ascii=False).encode("utf-8")
            digest = hashlib.sha256(data).hexdigest()
            editor = record_manager.replace_import(data, preview_digest=digest, expected_version=0, storage=storage)
            target = editor["records"][0]["id"]
            with self.assertRaises(ValueError):
                record_manager.set_category(target, "anything", expected_version=1, storage=storage)
            editor = record_manager.set_category(target, "general_education_elective", expected_version=1, storage=storage)
            self.assertEqual(editor["records"][0]["category"], "general_education_elective")
            editor = record_manager.replace_import(data, preview_digest=digest, expected_version=2, storage=storage)
            self.assertEqual(editor["records"][0]["category"], "general_education_elective")
            editor = record_manager.set_category(target, None, expected_version=3, storage=storage)
            self.assertIsNone(editor["records"][0]["category"])

    def test_assigned_courses_count_toward_their_category(self):
        mapped, details = _map_records([
            row("氣象與生活", 2, "general_education_elective"),
            row("性別與社會", 2, "general_education_elective"),
            row("某門外系課", 3, "free_elective"),
            row("服務學習課程(一)", 0, "not_counted"),
            row("尚未歸類", 2),
        ], has_status=True)
        progress = details["progress"]
        self.assertEqual(progress["general_education_elective"]["completed_credits"], 4)
        self.assertEqual(progress["general_education_elective"]["required_credits"], 18)
        self.assertEqual(progress["free_elective"]["completed_credits"], 3)
        self.assertEqual([item["title"] for item in mapped if item["curriculum_match"] is None], ["尚未歸類"])
        self.assertEqual(mapped[0]["curriculum_match"]["basis"], "user_assigned")
