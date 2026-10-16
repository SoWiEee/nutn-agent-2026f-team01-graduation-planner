"""Conditional graduation gap summaries from synthetic local record states."""

import unittest

from nutn_agent.graduation_gaps import gaps_payload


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
