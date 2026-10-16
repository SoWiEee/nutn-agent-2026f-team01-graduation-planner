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
            rows = [ROW, {**ROW, "term": "114-1"}, {**ROW, "course_code": "OTHER", "title": "資料探勘"}]
            input_file.write_text(json.dumps({"records": rows}, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(import_records(input_file, storage=storage), 3)
            self.assertEqual(json.loads(storage.read_text(encoding="utf-8"))["records"], rows)
            summary = private_summary(storage=storage)
            self.assertEqual((summary["status"], summary["mapped_count"], summary["unmatched_count"]), ("imported", 2, 1))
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
            self.assertFalse(storage.parent.exists())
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
        self.assertEqual(len(payload["public_sources"]), 23)
        self.assertEqual(sum(row["status"] == "exact_title_credit" for row in payload["course_mapping"]), 15)
        self.assertEqual(sum(row["status"] == "unverified" for row in payload["course_mapping"]), 8)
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
            response = student_records_payload(storage=storage)
            self.assertEqual(response["records"][0]["title"], rows[0]["title"])
            self.assertEqual(response["records"][0]["record_status"], "unknown")
            self.assertIsNone(response["records"][0]["curriculum_match"])
            self.assertEqual(response["summary"]["unmatched_count"], 2)
            self.assertEqual(response["progress"]["professional_required"]["completed_credits"], 0)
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

    def test_exact_title_and_credit_match_is_separate_from_completion_status(self):
        with TemporaryDirectory() as directory:
            storage = Path(directory) / "private" / "istu_records.json"
            rows = [
                {"term": "115-1", "title": "資料結構", "credits": 3},
                {"term": "115-1", "title": "邏輯設計實驗", "credits": 3},
                {"term": "115-1", "title": "未列入課程表", "credits": 3},
                {"term": "115-1", "title": "科技法律", "credits": 2},
            ]
            store_istu_snapshot(rows, storage=storage)
            response = student_records_payload(storage=storage)
            self.assertEqual(response["summary"]["mapped_count"], 2)
            self.assertEqual(response["summary"]["unmatched_count"], 2)
            self.assertEqual(response["records"][0]["curriculum_match"]["code"], "NN1018")
            self.assertEqual(response["records"][0]["record_status"], "unknown")
            self.assertEqual(response["records"][1]["credit_mismatch_candidates"][0]["code"], "NN1200")
            self.assertEqual(response["records"][3]["curriculum_match"]["category"], "college_core")
            self.assertEqual(response["progress"]["professional_required"]["completed_credits"], 0)
            self.assertEqual(response["progress"]["college_core"]["completed_credits"], 0)

    def test_named_core_rules_match_but_only_user_reported_passes_count(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "private"
            records_file = root / "student_records.json"
            input_file = root.parent / "input.json"
            rows = [
                {"term": "115-1", "course_code": "A1", "title": "科技法律", "credits": 2, "status": "passed"},
                {"term": "115-1", "course_code": "A2", "title": "運算思維與程式設計", "credits": 2, "status": "passed"},
                {"term": "115-1", "course_code": "A3", "title": "中文閱讀與書寫", "credits": 4, "status": "passed"},
                {"term": "115-1", "course_code": "A4", "title": "英文", "credits": 4, "status": "in_progress"},
                {"term": "115-1", "course_code": "A5", "title": "體育", "credits": 2, "status": "unknown"},
            ]
            input_file.write_text(json.dumps({"records": rows}, ensure_ascii=False), encoding="utf-8")
            import_records(input_file, storage=records_file)
            response = student_records_payload(
                storage=root / "istu_records.json", normalized_storage=records_file,
            )
        self.assertEqual(response["progress"]["college_core"]["completed_credits"], 4)
        self.assertEqual(response["progress"]["general_education_core"]["completed_credits"], 4)
        self.assertEqual(response["records"][0]["curriculum_match"]["code"], None)
        states = {item["title"]: item["status"] for item in response["requirement_checklist"]}
        self.assertEqual(states["科技法律"], "reported_passed")
        self.assertEqual(states["中文閱讀與書寫"], "reported_passed")
        self.assertEqual(states["英文"], "in_progress")
        self.assertEqual(states["體育"], "awaiting_confirmation")
        self.assertEqual(states["普通物理學"], "no_matching_record")
        self.assertTrue(any(item["category"] == "field_programs" for item in response["unresolved_requirements"]))

    def test_passed_status_counts_unique_112_requirements_from_local_import(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "private"
            istu_storage = root / "istu_records.json"
            normalized_storage = root / "student_records.json"
            store_istu_snapshot([{"term": "115-1", "title": "未知課程", "credits": 1}], storage=istu_storage)
            input_file = root.parent / "input.json"
            rows = [
                {"term": "115-1", "course_code": "159007", "title": "資料結構", "credits": 3, "status": "passed"},
                {"term": "114-1", "course_code": "159007", "title": "資料結構", "credits": 3, "status": "passed"},
                {"term": "114-2", "course_code": "159011", "title": "作業系統", "credits": 3, "status": "failed"},
                {"term": "114-2", "course_code": "159022", "title": "物件導向程式設計", "credits": 3, "status": "in_progress"},
            ]
            input_file.write_text(json.dumps({"records": rows}, ensure_ascii=False), encoding="utf-8")
            import_records(input_file, storage=normalized_storage)
            response = student_records_payload(storage=istu_storage)
            self.assertEqual(response["source"], "iSTU_user_export")
            self.assertEqual(response["summary"]["record_count"], 4)
            self.assertEqual(response["progress"]["professional_required"]["completed_credits"], 3)
            self.assertEqual(response["progress"]["professional_required"]["completed_courses"], 1)
            self.assertEqual(response["progress"]["professional_elective"]["completed_credits"], 0)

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
