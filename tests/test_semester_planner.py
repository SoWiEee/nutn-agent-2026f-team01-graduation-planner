import unittest

from nutn_agent.semester_planner import apply_plan_assignments, build_semester_plan


class SemesterPlannerTests(unittest.TestCase):
    def setUp(self):
        self.records: dict = {
            "status": "imported",
            "source": "iSTU_user_export",
            "progress": {
                "professional_elective": {"completed_credits": 0, "completed_courses": 0, "required_credits": 10},
            },
            "requirement_checklist": [
                {"code": "NN1001", "title": "微積分(一)", "credits": 3, "category": "professional_required", "status": "no_matching_record"},
                {"code": "NN1014", "title": "計算機概論", "credits": 3, "category": "professional_required", "status": "reported_passed"},
                {"code": "NN1004", "title": "程式設計(一)", "credits": 3, "category": "professional_required", "status": "in_progress"},
                {"code": "NN1005", "title": "程式設計實習(一)", "credits": 2, "category": "professional_required", "status": "awaiting_confirmation"},
                {"code": None, "title": "科技法律", "credits": 2, "category": "college_core", "status": "no_matching_record"},
            ],
            "unresolved_requirements": [{"category": "free_electives", "required_credits": 20, "status": "needs_mapping", "reason": "需分類"}],
        }
        self.history = {
            "source": {"title": "Public course list", "url": "https://example.test/list"},
            "covered_terms": ["114-1", "115-1"],
            "offerings": [
                {"term": "114-1", "course_code": "159001", "title": "微積分(一)", "credits": 3, "detail_url": "https://example.test/1"},
                {"term": "115-1", "course_code": "159001", "title": "微積分(一)", "credits": 3, "detail_url": "https://example.test/2"},
            ],
        }

    def test_plan_uses_user_pass_status_and_historical_semester_seasons(self):
        result = build_semester_plan(self.records, term_count=4, max_credits=15, history=self.history)
        self.assertEqual(result["status"], "conditional_preview")
        self.assertEqual([row["term"] for row in result["terms"]], ["115-2", "116-1", "116-2", "117-1"])
        self.assertEqual(result["terms"][0]["courses"], [])
        self.assertEqual(result["terms"][1]["courses"][0]["title"], "微積分(一)")
        self.assertEqual(result["terms"][1]["courses"][0]["record_status"], "no_matching_record")
        self.assertTrue(any(item["title"] == "程式設計(一)" for item in result["pending_confirmation"]))
        self.assertFalse(any(item["title"] == "計算機概論" for term in result["terms"] for item in term["courses"]))
        self.assertTrue(any(item["title"] == "科技法律" for item in result["unscheduled"]))
        self.assertTrue(any("不保證未來學期開課" in warning for warning in result["warnings"]))

    def test_rejects_out_of_range_planning_parameters(self):
        for kwargs in ({"max_credits": 25}, {"term_count": 9}, {"start_term": "bad"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                build_semester_plan(self.records, history=self.history, **kwargs)  # ty: ignore[invalid-argument-type]  # Deliberately invalid input.

    def test_priority_policy_rejects_non_string_types_and_preserves_legacy_default(self):
        default = build_semester_plan(self.records, history=self.history)
        explicit = build_semester_plan(self.records, history=self.history, priority_policy="required_first")
        self.assertEqual(default["basis_version"], explicit["basis_version"])
        self.assertNotIn("priority_policy", default)
        for invalid in (None, [], {}, 1, True, "selected-first"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                build_semester_plan(self.records, history=self.history, priority_policy=invalid)  # ty: ignore[invalid-argument-type]  # Deliberately invalid input.

    def test_unscheduled_reason_uses_selected_term_count(self):
        result = build_semester_plan(self.records, term_count=1, history=self.history)
        calculus = next(item for item in result["unscheduled"] if item["code"] == "NN1001")
        self.assertEqual(calculus["reason"], "1 學期範圍或每學期學分上限不足。")

    def test_basis_keys_and_assignment_verification(self):
        preview = build_semester_plan(self.records, term_count=4, history=self.history)
        self.assertEqual(64, len(preview["basis_version"]))
        self.assertEqual("conditional", preview["verification"]["status"])
        course = preview["terms"][1]["courses"][0]
        self.assertEqual("professional_required:NN1001", course["course_key"])
        moved = apply_plan_assignments(preview, {course["course_key"]: "117-1"})
        self.assertEqual([], moved["terms"][1]["courses"])
        self.assertEqual(course["course_key"], moved["terms"][3]["courses"][0]["course_key"])
        for assignments in ({"unknown:key": "117-1"}, {course["course_key"]: "116-2"},
                            {course["course_key"]: "118-1"}):
            with self.subTest(assignments=assignments), self.assertRaises(ValueError):
                apply_plan_assignments(preview, assignments)

    def test_basis_changes_for_projected_status_without_raw_record_rows(self):
        first = build_semester_plan(self.records, history=self.history)
        changed = {**self.records, "requirement_checklist": [dict(row) for row in self.records["requirement_checklist"]]}
        changed["requirement_checklist"][0]["status"] = "reported_passed"
        second = build_semester_plan(changed, history=self.history)
        self.assertNotEqual(first["basis_version"], second["basis_version"])
        self.assertNotIn("records", first)
        self.assertFalse(any(course["title"] == "微積分(一)" for term in second["terms"] for course in term["courses"]))

    def test_move_cannot_exceed_term_credit_cap(self):
        records = {**self.records, "requirement_checklist": [dict(row) for row in self.records["requirement_checklist"]]}
        records["requirement_checklist"].append({"code": "NN1999", "title": "候選乙", "credits": 3,
                                                  "category": "professional_required", "status": "no_matching_record"})
        history = {**self.history, "offerings": [*self.history["offerings"],
            {"term": "115-1", "course_code": "159999", "title": "候選乙", "credits": 3,
             "detail_url": "https://example.test/3"}]}
        preview = build_semester_plan(records, max_credits=3, term_count=4, history=history)
        with self.assertRaises(ValueError):
            apply_plan_assignments(preview, {"professional_required:NN1999": "116-1"})


if __name__ == "__main__":
    unittest.main()
