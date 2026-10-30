import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nutn_agent.generation import rewrite_question
from nutn_agent.semantic_rewrite import rewrite_course_query, rewrite_course_question


PUBLIC = ["課綱主題包含 OpenGL 與幾何轉換。"]


class SemanticRewriteTests(unittest.TestCase):
    def test_public_bilingual_phrase_boundary_is_shared_by_both_rewrites(self):
        phrase = "Final Project Demo & Presentation"
        self.assertEqual(len(phrase), 33)
        public = [f"期末專題：{phrase}。" + "A" * 65]
        query_client = self.client({"phrases": [phrase]})
        self.assertEqual(rewrite_course_query(query_client, "fixture", "最後交什麼？", "", public), [phrase])
        self.assertEqual(query_client.models.generate_content.call_args.kwargs["config"]
                         ["response_json_schema"]["properties"]["phrases"]["items"]["maxLength"], 64)
        question_client = self.client({"out_of_scope": False, "phrases": [phrase],
                                       "aspects": ["final_outcome"]})
        self.assertEqual(rewrite_course_question(question_client, "fixture", "最後交什麼？", public),
                         {"phrases": [phrase], "aspects": ["final_outcome"]})
        too_long = "A" * 65
        with self.assertRaises(ValueError):
            rewrite_course_query(self.client({"phrases": [too_long]}), "fixture", "最後交什麼？", "", public)
        with self.assertRaises(ValueError):
            rewrite_course_question(self.client({"out_of_scope": False, "phrases": [too_long],
                                                 "aspects": ["final_outcome"]}),
                                    "fixture", "最後交什麼？", public)

    def test_valid_public_phrase_survives_model_paraphrase_in_same_response(self):
        phrase = "Final Project Demo & Presentation"
        invented = "期末分量列出圖學基鑑檢查"
        public = [f"第 18 週安排 {phrase}。補充評量列出圖學實驗檢查。"]
        question = "這堂最後會交出什麼東西"
        self.assertEqual(rewrite_course_question(
            self.client({"out_of_scope": False, "phrases": [phrase, invented],
                         "aspects": ["final_outcome"]}), "fixture", question, public),
            {"phrases": [phrase], "aspects": ["final_outcome"]})
        self.assertEqual(rewrite_course_query(
            self.client({"phrases": [phrase, invented]}), "fixture", question, "", public),
            [phrase])

    def client(self, payload):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(
            text=json.dumps(payload, ensure_ascii=False))
        return client

    def test_colloquial_syllabus_question_uses_only_public_phrase_and_aspect(self):
        client = self.client({"out_of_scope": False, "phrases": ["幾何轉換"],
                              "aspects": ["course_topics"]})
        result = rewrite_course_question(client, "fixture", "這門課怎麼做圖形變化？", PUBLIC)
        self.assertEqual(result, {"phrases": ["幾何轉換"], "aspects": ["course_topics"]})
        client.models.generate_content.assert_called_once()

    def test_invalid_facets_phrases_and_extra_fields_fail_closed(self):
        invalid = (
            {"out_of_scope": False, "phrases": ["畢業門檻"], "aspects": ["course_topics"]},
            {"out_of_scope": False, "phrases": ["OpenGL"], "aspects": ["graduation_rules"]},
            {"out_of_scope": False, "phrases": ["OpenGL"], "aspects": ["course_topics"], "course_id": "fake"},
        )
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                rewrite_course_question(self.client(payload), "fixture", "怎麼做圖形變化？", PUBLIC)

    def test_graduation_and_future_request_stops_without_model_call(self):
        client = self.client({"out_of_scope": False, "phrases": ["OpenGL"],
                              "aspects": ["course_topics"]})
        self.assertIsNone(rewrite_course_question(client, "fixture", "我畢業還差什麼？", PUBLIC))
        self.assertIsNone(rewrite_course_question(client, "fixture", "這門課下學期會開嗎？", PUBLIC))
        client.models.generate_content.assert_not_called()

    def test_wrapper_closes_client_and_provider_error_returns_none(self):
        client = self.client({"out_of_scope": False, "phrases": ["OpenGL"],
                              "aspects": ["course_topics"]})
        with patch("nutn_agent.generation._load_setting", return_value="fixture"), \
                patch("nutn_agent.generation._create_agent_platform_client", return_value=client):
            self.assertEqual(rewrite_question("怎麼做圖形變化？", PUBLIC),
                             {"phrases": ["OpenGL"], "aspects": ["course_topics"], "model_requests": 1})
        client.close.assert_called_once()
        failed = Mock()
        failed.models.generate_content.side_effect = RuntimeError("synthetic failure")
        with patch("nutn_agent.generation._load_setting", return_value="fixture"), \
                patch("nutn_agent.generation._create_agent_platform_client", return_value=failed):
            self.assertEqual(rewrite_question("怎麼做圖形變化？", PUBLIC),
                             {"phrases": [], "aspects": [], "model_requests": 1})
        failed.close.assert_called_once()

    def test_wrapper_prefilter_and_missing_project_cost_zero_calls(self):
        client = self.client({"out_of_scope": False, "phrases": ["OpenGL"],
                              "aspects": ["course_topics"]})
        with patch("nutn_agent.generation._load_setting", return_value="fixture"), \
                patch("nutn_agent.generation._create_agent_platform_client", return_value=client):
            self.assertEqual(rewrite_question("畢業還差什麼？", PUBLIC)["model_requests"], 0)
        client.models.generate_content.assert_not_called()
        with patch("nutn_agent.generation._load_setting", return_value=""), \
                patch("nutn_agent.generation._create_agent_platform_client") as create_client:
            self.assertEqual(rewrite_question("怎麼做圖形變化？", PUBLIC),
                             {"phrases": [], "aspects": [], "model_requests": 0})
        create_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
