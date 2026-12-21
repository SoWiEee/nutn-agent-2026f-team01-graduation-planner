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
