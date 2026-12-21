"""A withdrawn course can be removed from the managed records."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from nutn_agent import record_manager


class RemoveRecordTests(unittest.TestCase):
    def test_remove_drops_one_row_and_checks_the_version(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory) / "managed_records.json"
            data = json.dumps({"records": [
                {"term": "115-1", "course_code": "NN1068", "title": "無線通訊網路", "credits": 3, "status": "in_progress"},
                {"term": "115-1", "course_code": "NN9001", "title": "深度學習", "credits": 3, "status": "in_progress"},
            ]}, ensure_ascii=False).encode("utf-8")
            editor = record_manager.replace_import(
                data, preview_digest=hashlib.sha256(data).hexdigest(), expected_version=0, storage=storage)
            target = next(row["id"] for row in editor["records"] if row["title"] == "無線通訊網路")
            with self.assertRaises(record_manager.RecordConflict):
                record_manager.remove_record(target, expected_version=0, storage=storage)
            after = record_manager.remove_record(target, expected_version=1, storage=storage)
            self.assertEqual([row["title"] for row in after["records"]], ["深度學習"])
            self.assertEqual(after["version"], 2)
            with self.assertRaises(ValueError):
                record_manager.remove_record(target, expected_version=2, storage=storage)
