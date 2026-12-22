"""The school checklist's changes to the 112 table apply when records are matched."""

import unittest

from nutn_agent.student_records import _map_records


def row(title, credits, status="passed", term="113-1"):
    return {"term": term, "title": title, "credits": credits, "status": status}


class CohortAmendmentTests(unittest.TestCase):
    def setUp(self):
        self.mapped, self.details = _map_records([
            row("數位電路設計", 3), row("數位電路實驗", 2),
            row("畢業專題實作(一)", 2), row("畢業專題實作(二)", 2, "in_progress"),
            row("中文閱讀與書寫(一)", 2), row("中文閱讀與書寫(二)", 2),
            row("英文B(一)", 2), row("體育(一)", 1),
        ], has_status=True)
        self.state = {item["code"] or item["title"]: item["status"]
                      for item in self.details["requirement_checklist"]}

    def test_renamed_course_satisfies_the_old_requirement(self):
        self.assertEqual(self.state["NN1199"], "reported_passed")
        self.assertEqual(self.state["NN1200"], "reported_passed")

    def test_project_courses_use_two_credits(self):
        self.assertEqual(self.state["NN1053"], "reported_passed")
        self.assertEqual(self.state["NN1062"], "in_progress")

    def test_seminar_is_no_longer_required(self):
        self.assertNotIn("NN1099", self.state)

    def test_core_series_counts_once_complete(self):
        self.assertEqual(self.state["中文閱讀與書寫"], "reported_passed")
        self.assertNotEqual(self.state["英文"], "reported_passed")
        self.assertEqual(self.details["progress"]["general_education_core"]["completed_credits"], 4)

    def test_elective_overflow_flows_into_free_electives(self):
        _, details = _map_records([
            row(title, 3) for title in ("雲端計算", "物聯網", "人工智慧", "軟體工程", "數值方法")
        ], has_status=True)
        free = details["progress"]["free_elective"]
        self.assertEqual(details["progress"]["professional_elective"]["completed_credits"], 10)
        self.assertEqual(details["progress"]["professional_elective"]["to_free_elective"], 5)
        self.assertEqual((free["completed_credits"], free["required_credits"]), (5, 20))

    def test_checklist_changes_reported_by_the_student(self):
        _, details = _map_records([
            row("深度學習", 3), row("生成式AI應用系統與工程", 3),
        ], has_status=True)
        progress = details["progress"]
        self.assertEqual(progress["professional_required"]["required_credits"], 71)
        self.assertEqual(progress["professional_elective"]["completed_credits"], 3)
        self.assertEqual(progress["free_elective"]["completed_credits"], 3)


class OtherCreditsTests(unittest.TestCase):
    """數位系統實驗 counts 2 credits in the 112 table but ran with 3 in 114-2."""

    def plan(self, *rows, **options):
        from nutn_agent.semester_planner import build_semester_plan
        records, details = _map_records(list(rows), has_status=True)
        payload = {"status": "imported", "records": records, **details}
        item = next(item for item in details["requirement_checklist"] if item["title"] == "數位系統實驗")
        plan = build_semester_plan(payload, start_term="115-2", term_count=4, **options)
        planned = [course for part in (plan["unscheduled"], *(term["courses"] for term in plan["terms"]))
                   for course in part if course["title"] == "數位系統實驗"]
        return payload, item, plan, planned

    def test_taken_with_other_credits_waits_for_confirmation(self):
        from nutn_agent.graduation_gaps import gaps_payload, graduation_answer
        for status in ("passed", "in_progress", "unknown"):
            for selected in (None, ["past:NN1067"]):
                with self.subTest(status=status, selected=selected):
                    payload, item, plan, planned = self.plan(
                        row("數位系統實驗", 3, status, "114-2"), selected_course_ids=selected)
                    self.assertEqual(item["status"], "awaiting_confirmation")
                    self.assertEqual(item["taken"], {"term": "114-2", "credits": 3})
                    self.assertEqual(payload["progress"]["professional_required"]["completed_credits"], 0)
                    self.assertEqual(planned, [])
                    self.assertIn("數位系統實驗", [course["title"] for course in plan["pending_confirmation"]])
                    self.assertTrue(any("114-2 修的是 3 學分" in text for text in plan["warnings"]))
                    if selected:
                        self.assertIn("3 學分版", plan["excluded_reasons"]["past:NN1067"])
                    gaps = gaps_payload(payload)
                    self.assertNotIn("unmapped_records", {gap["category"] for gap in gaps["unresolved"]})
                    self.assertIn("能否採計請先問系辦", graduation_answer(gaps, "我還差多少學分"))

    def test_two_unconfirmed_rows_are_one_question(self):
        from nutn_agent.graduation_gaps import gaps_payload
        payload, *_ = self.plan(row("數位系統實驗", 3, "unknown", "113-2"), row("數位系統實驗", 3, "passed", "114-2"),
                                row("沒對照的課", 2))
        reasons = {gap["category"]: gap["reason"] for gap in gaps_payload(payload)["unresolved"]}
        self.assertIn("1 筆課程無法對應", reasons["unmapped_records"])
        self.assertIn("other_credits", reasons)

    def test_failing_it_or_matching_credits_is_not_a_question(self):
        _, item, _, planned = self.plan(row("數位系統實驗", 3, "failed", "114-2"))
        self.assertEqual((item["status"], len(planned)), ("no_matching_record", 1))
        _, item, _, planned = self.plan(row("數位系統實驗", 2, "passed", "113-2"), row("數位系統實驗", 3, "passed", "114-2"))
        self.assertEqual((item["status"], "taken" in item, planned), ("reported_passed", False, []))
        _, item, _, planned = self.plan(row("數位系統實驗", 2, "failed", "113-2"), row("數位系統實驗", 3, "passed", "114-2"))
        self.assertEqual((item["status"], planned), ("awaiting_confirmation", []))

    def test_the_student_can_say_it_does_not_count(self):
        _, item, _, planned = self.plan({**row("數位系統實驗", 3, term="114-2"), "category": "not_counted"})
        self.assertEqual((item["status"], len(planned)), ("no_matching_record", 1))
