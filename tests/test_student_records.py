"""Private import boundary and public source-summary regressions."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nutn_agent.student_records import (
    import_records,
    private_summary,
    read_istu_snapshot,
    sources_payload,
    store_istu_snapshot,
    student_records_payload,
    validate_istu_records,
    validate_records,
)


ROW = {"term": "115-1", "course_code": "159024", "title": "計算機圖學", "credits": 3, "status": "passed"}


class StudentRecordTests(unittest.TestCase):
    def test_accepts_minimal_normalized_record_and_exact_offering_term_mapping(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            input_file = root / "input.json"
            storage = root / "private" / "student_records.json"
            rows = [ROW, {**ROW, "term": "114-1"}, {**ROW, "course_code": "OTHER", "title": "計算機圖學"}]
            input_file.write_text(json.dumps({"records": rows}, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(import_records(input_file, storage=storage), 3)
            self.assertEqual(json.loads(storage.read_text(encoding="utf-8"))["records"], rows)
            summary = private_summary(storage=storage)
            self.assertEqual((summary["status"], summary["mapped_count"], summary["unmatched_count"]), ("imported", 1, 2))
            self.assertEqual(summary["record_count"], 3)
            self.assertEqual(summary["storage"], "local_only")
            self.assertNotIn("計算機圖學", json.dumps(summary, ensure_ascii=False))
            self.assertNotIn("159024", json.dumps(summary))

    def test_rejects_extra_identity_grade_password_and_invalid_values(self):
        bad_rows = [
            {**ROW, "student_id": "sensitive"}, {**ROW, "password": "sensitive"},
            {**ROW, "grade": 90}, {**ROW, "credits": True}, {**ROW, "credits": float("nan")},
            {**ROW, "credits": 31}, {**ROW, "status": "excellent"},
            {**ROW, "status": ["passed"]}, {**ROW, "status": {"value": "passed"}},
            {**ROW, "term": "１１５-1"}, {**ROW, "course_code": "BAD\u200bCODE"},
            {**ROW, "title": "A" * 121},
        ]
        for row in bad_rows:
            with self.subTest(row=row), self.assertRaises(ValueError):
                validate_records({"records": [row]})
        for payload in ({"records": [], "name": "sensitive"}, {"records": [ROW] * 501}):
            with self.assertRaises(ValueError):
                validate_records(payload)
        with self.assertRaisesRegex(ValueError, "Duplicate record"):
            validate_records({"records": [ROW, {**ROW, "title": "Different title"}]})

    def test_failed_import_preserves_prior_file_and_replace_is_explicit(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            input_file = root / "input.json"
            storage = root / "private" / "student_records.json"
            input_file.write_text(json.dumps({"records": [ROW]}, ensure_ascii=False), encoding="utf-8")
            import_records(input_file, storage=storage)
            original = storage.read_bytes()
            with self.assertRaises(FileExistsError):
                import_records(input_file, storage=storage)
            for invalid in (b'{"records":[],"records":[]}', b'{"records":[{"grade":90}]}', b"x" * 262_145):
                input_file.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    import_records(input_file, replace=True, storage=storage)
                self.assertEqual(storage.read_bytes(), original)
            input_file.write_text(json.dumps({"records": []}), encoding="utf-8")
            self.assertEqual(import_records(input_file, replace=True, storage=storage), 0)
            self.assertEqual(private_summary(storage=storage)["record_count"], 0)

    def test_missing_and_corrupt_private_file_have_safe_summary(self):
        with TemporaryDirectory() as directory:
            storage = Path(directory) / "private" / "student_records.json"
            self.assertEqual(private_summary(storage=storage)["status"], "not_imported")
            storage.parent.mkdir()
            storage.write_text('{"student_id":"secret"}', encoding="utf-8")
            summary = private_summary(storage=storage)
            self.assertEqual(summary["status"], "invalid")
            self.assertEqual(summary["record_count"], 0)
            self.assertNotIn("secret", json.dumps(summary))

    def test_sources_contract_keeps_private_rows_out(self):
        with TemporaryDirectory() as directory:
            payload = sources_payload(storage=Path(directory) / "missing.json")
        self.assertEqual(set(payload), {"public_sources", "graduation_rules", "offering_history", "planned_term_offerings", "course_mapping", "private_record"})
        self.assertEqual(len(payload["public_sources"]), 4)
        self.assertTrue(all(row["curriculum_code"] is None and row["status"] == "unverified" for row in payload["course_mapping"]))
        self.assertEqual(payload["graduation_rules"]["cohort"], 112)
        self.assertTrue(all(set(row) == {"title", "url", "version"} for row in payload["graduation_rules"]["sources"]))

    def test_istu_snapshot_is_private_validated_and_summarized_without_rows(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            storage = root / "private" / "istu_records.json"
            rows = [
                {"term": "115-1", "title": "匿名測試課程", "credits": 3},
                {"term": "114-2", "title": "另一門匿名課程", "credits": 0},
            ]
            self.assertEqual(store_istu_snapshot(rows, storage=storage), 2)
            self.assertEqual(read_istu_snapshot(storage=storage)["records"], rows)
            self.assertEqual(student_records_payload(storage=storage)["records"], rows)
            if os.name == "posix":
                self.assertEqual(oct(storage.stat().st_mode & 0o777), "0o600")
            summary = private_summary(storage=root / "private" / "student_records.json")
            self.assertEqual(
                (summary["status"], summary["record_count"], summary["mapped_count"], summary["unmatched_count"]),
                ("imported", 2, 0, 2),
            )
            self.assertNotIn("匿名測試課程", json.dumps(summary, ensure_ascii=False))
            self.assertNotIn("records", json.dumps(sources_payload(storage=root / "private" / "student_records.json")))
            with self.assertRaises(FileExistsError):
                store_istu_snapshot(rows, storage=storage)

    def test_istu_snapshot_rejects_identity_status_and_duplicate_rows(self):
        row = {"term": "115-1", "title": "匿名課程", "credits": 3}
        bad_rows = [
            [{**row, "student_id": "sensitive"}],
            [{**row, "status": "passed"}],
            [{**row, "credits": True}],
            [{**row, "credits": 31}],
            [{**row, "term": "115-3"}],
            [{**row, "title": "課\u200b程"}],
            [row, row],
        ]
        for records in bad_rows:
            with self.subTest(records=records), self.assertRaises(ValueError):
                validate_istu_records(records)


if __name__ == "__main__":
    unittest.main()
