"""User-facing Week 4 web answers and evidence gate."""

import unittest

from nutn_agent.web import answer_question, classify_question, load_data


class WebAnswerTests(unittest.TestCase):
    def test_rag_question_runs_read_course_tool_before_retrieval(self):
        result = answer_question("計算機圖學會學到哪些內容？")
        self.assertEqual("tool_executed", result["tool_use"]["status"])
        trace = result["tool_use"]["trace"]
        self.assertEqual("read_course_data", trace["model_proposal"]["name"])
        self.assertEqual("passed", trace["host_validation"])
        self.assertTrue(trace["tool_result"]["read_only"])
        self.assertEqual(trace["tool_result"], trace["function_response"]["result"])

    def test_fixed_question_reports_all_evidence(self):
        result = answer_question("計算機圖學的課綱主題和期末專題成果是什麼？")
        self.assertEqual(result["status"], "answered")
        self.assertEqual((result["retrieval"]["covered"], result["retrieval"]["total"]), (3, 3))
        self.assertEqual(result["generation"]["fact_coverage"], "3/3")
        self.assertFalse(result["generation"]["llm_actually_called"])
        self.assertEqual(len(result["retrieval"]["candidates"]), 3)

    def test_missing_project_format_stops_before_generation(self):
        result = answer_question("期末專題一定要用 Unity 做 3D 遊戲嗎？")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["answer"])
        self.assertEqual(result["retrieval"]["missing_aspects"], ["project_format"])
        self.assertFalse(result["generation"]["llm_actually_called"])

    def test_unrecognized_question_is_not_answered(self):
        result = answer_question("今天學校午餐吃什麼？")
        self.assertEqual(result["status"], "unsupported")
        self.assertIsNone(result["answer"])

    def test_graduation_question_is_out_of_scope(self):
        result = answer_question("我已修多少學分才能畢業？")
        self.assertEqual(result["status"], "unsupported")

    def test_custom_question_routes_to_topics(self):
        _, _, fixtures = load_data()
        case = classify_question("這門課會學到什麼？", fixtures)
        self.assertEqual(case["required_aspects"], ["course_topics"])

    def test_rejects_long_question(self):
        with self.assertRaises(ValueError):
            answer_question("課" * 501)


if __name__ == "__main__":
    unittest.main()
