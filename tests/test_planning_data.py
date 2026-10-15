import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLANNING = ROOT / "data" / "planning"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class PlanningDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.student = load_json(PLANNING / "student_example.json")
        cls.official = load_json(PLANNING / "official_data_status.json")
        cls.rules = load_json(PLANNING / "graduation_rules_112.json")
        cls.cases = load_json(PLANNING / "evaluation_cases.json")["cases"]
        cls.sources = load_json(ROOT / "data" / "source_registry.json")["sources"]
        cls.courses = {source["course_id"]: source for source in cls.sources}

    def test_synthetic_progress_and_plan_reference_known_courses(self):
        student = self.student
        self.assertEqual("synthetic_example", student["status"])
        self.assertEqual("synthetic_self_report", student["progress"]["source"])
        self.assertFalse(student["progress"]["official_record_verified"])
        completed = student["progress"]["completed_courses"]
        self.assertEqual(len(completed), len({course["course_id"] for course in completed}))
        for course in completed:
            self.assertEqual(self.courses[course["course_id"]]["credits"], course["credits"])
        for term in student["semester_plan_example"]:
            self.assertEqual("unverified", term["offering_status"])
            self.assertEqual("unverified", term["graduation_fit_status"])
            self.assertTrue(set(term["candidate_course_ids"]) <= self.courses.keys())
        for path in PLANNING.glob("*.json"):
            self.assertFalse(
                re.search(r"S\d{8}|student_id|password|api_key|email|grade", path.read_text(encoding="utf-8"), re.I),
                path.name,
            )

    def test_official_rules_and_current_term_course_catalog_keep_scope_explicit(self):
        self.assertEqual(
            {"graduation_rules", "offering_history", "planned_term_offerings"},
            set(self.official),
        )
        registry = self.official["graduation_rules"]
        self.assertEqual("partial_verified", registry["status"])
        self.assertEqual(112, registry["applicable_cohort"])
        self.assertEqual("2026-10-09", registry["verified_at"])
        self.assertEqual("data/planning/graduation_rules_112.json", registry["relative_file_path"])
        self.assertEqual(self.rules["sources"]["curriculum"]["url"], registry["official_source_url"])
        self.assertTrue(registry["needed"])
        self.assertEqual(112, self.rules["entry_academic_year"])
        self.assertEqual("partial_verified", self.rules["status"])
        self.assertEqual(registry["verified_at"], self.rules["checked_at"])
        self.assertEqual(self.rules, load_json(ROOT / registry["relative_file_path"]))
        self.assertEqual(
            {"curriculum", "general_education", "school_rules", "english", "passport", "academic_ethics"},
            set(self.rules["sources"]),
        )
        for source in self.rules["sources"].values():
            self.assertRegex(source["url"], r"^https://[^/]+\.nutn\.edu\.tw/")
            self.assertTrue(source["title"])
            self.assertTrue(source["version"])
        self.assertTrue(self.rules["unresolved"])
        offering_history = self.official["offering_history"]
        self.assertEqual("partial_verified", offering_history["status"])
        self.assertEqual(
            ["112-1", "112-2", "113-1", "113-2", "114-1", "114-2", "115-1"],
            offering_history["covered_terms"],
        )
        history = load_json(ROOT / offering_history["relative_file_path"])
        self.assertEqual(219, len(history["offerings"]))
        self.assertTrue(offering_history["official_source_url"].startswith("https://ecourse.nutn.edu.tw/"))
        self.assertTrue(offering_history["needed"])
        planned = self.official["planned_term_offerings"]
        self.assertEqual("missing", planned["status"])
        self.assertIsNone(planned["official_source_url"])
        self.assertIsNone(planned["verified_at"])
        self.assertTrue(planned["needed"])

    def test_cohort_112_credit_requirements_are_consistent(self):
        requirements = self.rules["credit_requirements"]
        self.assertEqual(132, requirements["minimum_total"]["credits"])
        self.assertEqual(
            132,
            sum(requirements[key]["minimum_credits"] for key in (
                "general_education", "college_core", "professional_required", "professional_elective", "free_elective"
            )),
        )
        courses = self.rules["required_professional_courses"]["courses"]
        self.assertEqual(27, len(courses))
        self.assertEqual(27, len({course["code"] for course in courses}))
        self.assertEqual(70, sum(course["credits"] for course in courses))
        self.assertEqual(requirements["professional_required"]["minimum_credits"], sum(course["credits"] for course in courses))
        electives = self.rules["professional_elective_courses"]
        self.assertEqual(35, len(electives))
        self.assertEqual(35, len({course["code"] for course in electives}))
        self.assertTrue(all(course["title_zh"] and course["title_en"] and course["credits"] == 3 for course in electives))
        self.assertIsNone(self.rules["field_programs"]["eligible_courses"])
        self.assertEqual("unresolved", self.rules["field_programs"]["eligible_courses_status"])
        self.assertEqual("113", self.student["cohort_entry_year"])
        cohort_cases = (case for case in self.cases if "cohort_entry_year" in case["input"])
        self.assertEqual({"113"}, {case["input"]["cohort_entry_year"] for case in cohort_cases})

    def test_cases_have_valid_references_and_unrun_expectations(self):
        self.assertEqual(7, len(self.cases))
        self.assertEqual(len(self.cases), len({case["case_id"] for case in self.cases}))
        source_ids = {source["source_id"] for source in self.sources}
        for case in self.cases:
            self.assertEqual("not_run", case["status"])
            self.assertTrue(case["future_llm_rubric"])
            expected = case["deterministic_expectation"]
            self.assertTrue(expected)
            self.assertTrue(set(case["input"].get("course_ids", [])) <= self.courses.keys())
            self.assertTrue(set(expected.get("required_source_ids", [])) <= source_ids)
            self.assertTrue(set(expected.get("missing_data", [])) <= {*self.official, "completed_courses"})
            self.assertTrue(set(case["input"].get("completed_course_ids", [])) <= self.courses.keys())
        self.assertEqual(
            {"course-comparison", "missing-graduation-rules", "missing-progress", "duplicate-completed-course", "missing-offering-evidence", "write-confirmation-idempotency", "untrusted-instructions"},
            {case["case_id"] for case in self.cases},
        )
        offering_case = next(case for case in self.cases if case["case_id"] == "missing-offering-evidence")
        self.assertEqual(["planned_term_offerings"], offering_case["deterministic_expectation"]["missing_data"])


if __name__ == "__main__":
    unittest.main()
