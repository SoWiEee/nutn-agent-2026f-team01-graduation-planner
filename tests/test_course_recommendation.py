import unittest
import json
from unittest.mock import patch

from nutn_agent.course_recommendation import interest_matches


class CourseRecommendationTests(unittest.TestCase):
    def test_lexical_interest_match_returns_cited_public_evidence(self):
        result = interest_matches("想學 OpenGL 和幾何轉換")
        self.assertEqual(result["catalog_terms"], ["115-1"])
        self.assertTrue(result["matches"])
        match = result["matches"][0]
        self.assertEqual(match["course_id"], "computer-graphics")
        self.assertTrue(match["evidence"])
        self.assertIn("OpenGL", " ".join(item["text"] for item in match["evidence"]))
        self.assertTrue(match["url"].startswith("https://ecourse.nutn.edu.tw/"))

    def test_no_lexical_overlap_does_not_invent_a_recommendation(self):
        self.assertEqual(interest_matches("zzqxv blorf")["matches"], [])

    def test_query_length_is_bounded(self):
        for query in ("", " " * 501, "x" * 501, None):
            with self.subTest(query=query), self.assertRaises(ValueError):
                interest_matches(query)

    def test_gemini_mode_sends_only_interest_and_public_candidates_then_validates_ids(self):
        offline = interest_matches("OpenGL 幾何轉換")
        course = offline["matches"][0]
        locator = course["evidence"][0]["locator"]
        response_text = json.dumps({"matches": [{
            "course_id": course["course_id"], "reason": "課綱文字涵蓋相關主題。",
            "evidence_locator": locator,
        }]}, ensure_ascii=False)

        class FakeClient:
            closed = False

            class Models:
                @staticmethod
                def generate_content(*, model, contents, config):
                    self.assertIn("探索文字：OpenGL 幾何轉換", contents)
                    self.assertIn(course["course_id"], contents)
                    self.assertNotIn('"records":', contents)
                    self.assertEqual(config["response_mime_type"], "application/json")
                    self.assertEqual(config["response_json_schema"]["properties"]["matches"]["maxItems"], 3)
                    return type("Response", (), {
                        "text": response_text,
                        "usage_metadata": type("Usage", (), {"prompt_token_count": 14, "candidates_token_count": 8, "total_token_count": 22})(),
                    })()

            models = Models()

            def close(self):
                self.closed = True

        client = FakeClient()
        with patch("nutn_agent.course_recommendation._load_setting", return_value="local-project"), \
                patch("nutn_agent.course_recommendation._create_agent_platform_client", return_value=client):
            result = interest_matches("OpenGL 幾何轉換", "gemini_enterprise")
        self.assertEqual(result["matches"][0]["course_id"], course["course_id"])
        self.assertEqual(result["matches"][0]["explanation"]["evidence_locator"], locator)
        self.assertEqual(result["usage"]["total_tokens"], 22)
        self.assertTrue(client.closed)


if __name__ == "__main__":
    unittest.main()
