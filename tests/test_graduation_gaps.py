"""Conditional graduation gap summaries from synthetic local record states."""

import unittest

from nutn_agent.graduation_gaps import gaps_payload, graduation_answer


class GraduationGapsTests(unittest.TestCase):
    def test_unknown_mapped_record_does_not_count_as_passed(self):
        records = {
            "status": "imported",
            "progress": {"professional_required": {"required_credits": 70, "completed_credits": 0}},
            "requirement_checklist": [{"category": "professional_required", "code": "NN1018",
                                       "title": "資料結構", "credits": 3, "status": "awaiting_confirmation"}],
            "records": [{"record_status": "unknown", "curriculum_match": {"code": "NN1018"}}],
        }

        result = gaps_payload(records)

        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["categories"][0]["reported_passed_credits"], 0)
        self.assertEqual(result["categories"][0]["remaining_credits"], 70)
        self.assertEqual(result["categories"][0]["items"][0]["status"], "awaiting_confirmation")
        self.assertEqual(result["unresolved"][0]["category"], "unknown_status")
        self.assertIn("未知狀態不能計入", result["next_action"])

    def test_user_reported_pass_counts_but_remains_conditional(self):
        records = {
            "status": "imported",
            "progress": {"professional_required": {"required_credits": 70, "completed_credits": 3}},
            "requirement_checklist": [{"category": "professional_required", "code": "NN1018",
                                       "title": "資料結構", "credits": 3, "status": "reported_passed"}],
            "records": [{"record_status": "passed", "curriculum_match": {"code": "NN1018"}}],
        }

        result = gaps_payload(records)

        self.assertEqual(result["categories"][0]["reported_passed_credits"], 3)
        self.assertEqual(result["categories"][0]["remaining_credits"], 67)
        self.assertEqual(result["categories"][0]["items"], [])
        self.assertIn("官方成績", result["next_action"])

    def test_other_cohort_does_not_receive_112_rules(self):
        result = gaps_payload({"status": "imported"}, entry_year=113)

        self.assertEqual(result["status"], "unsupported_cohort")
        self.assertEqual(result["categories"], [])
        self.assertIn("112", result["next_action"])


if __name__ == "__main__":
    unittest.main()


class GraduationAnswerTests(unittest.TestCase):
    def test_answer_names_each_short_category_and_total(self):
        gaps = gaps_payload({"status": "imported", "progress": {
            "professional_required": {"required_credits": 70, "completed_credits": 62},
            "professional_elective": {"required_credits": 10, "completed_credits": 27},
            "college_core": {"required_credits": 4, "completed_credits": 4},
            "general_education_core": {"required_credits": 10, "completed_credits": 0},
        }, "records": []})
        answer = graduation_answer(gaps)
        self.assertIn("專業必修還差 8 學分（62 / 70）", answer)
        self.assertIn("通識核心還差 10 學分（0 / 10）", answer)
        self.assertIn("共還差 18 學分", answer)
        self.assertIn("專業選修、院核心已達門檻", answer)

    def test_other_cohort_gets_the_next_action(self):
        gaps = gaps_payload({"progress": {}}, entry_year=113)
        self.assertEqual(graduation_answer(gaps), gaps["next_action"])

    def test_met_electives_do_not_list_untaken_courses(self):
        gaps = gaps_payload({"status": "imported", "progress": {
            "professional_elective": {"required_credits": 10, "completed_credits": 12},
        }, "requirement_checklist": [
            {"title": "雲端計算", "credits": 3, "status": "no_matching_record", "code": "NN1179",
             "category": "professional_elective"},
            {"title": "無線通訊網路", "credits": 3, "status": "in_progress", "code": "NN1068",
             "category": "professional_elective"},
        ], "records": []})
        elective = next(c for c in gaps["categories"] if c["category"] == "professional_elective")
        self.assertEqual([item["title"] for item in elective["items"]], ["無線通訊網路"])

    def test_the_reply_follows_the_question(self):
        gaps = gaps_payload({"status": "imported", "progress": {
            "professional_required": {"required_credits": 71, "completed_credits": 41},
        }, "records": [
            {"title": "程式設計(二)", "record_status": "failed", "curriculum_match": {"code": "NN1016"}},
            {"title": "線性代數", "record_status": "failed", "curriculum_match": {"code": "NN1017"}},
            {"title": "線性代數", "record_status": "passed", "curriculum_match": {"code": "NN1017"}},
        ]})
        self.assertIn("需要重修的必修有「程式設計(二)」", graduation_answer(gaps, "我還差什麼"))
        self.assertNotIn("線性代數", graduation_answer(gaps, "我還差什麼"))
        self.assertIn("3 筆紀錄", graduation_answer(gaps, "你確定嗎？怎麼算出來的？"))
        worried = graduation_answer(gaps, "我會延畢嗎？壓力好大，睡不好")
        for part in ("擔心很正常", "還差 30 學分", "2 個學期", "諮商"):
            self.assertIn(part, worried)
        self.assertIn("沒有收錄抵免規則", graduation_answer(gaps, "我是轉學生，學分怎麼抵免"))

    def test_without_records_it_states_the_requirement_not_a_gap(self):
        gaps = gaps_payload({"status": "not_imported", "progress": {
            "professional_required": {"required_credits": 71, "completed_credits": 0}}, "records": []})
        reply = graduation_answer(gaps, "我是 115 入學的新生，畢業要修什麼")
        for part in ("還沒有匯入", "132 學分", "115 入學"):
            self.assertIn(part, reply)
        self.assertNotIn("還差", reply)
