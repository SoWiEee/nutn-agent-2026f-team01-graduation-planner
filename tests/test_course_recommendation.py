import unittest
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nutn_agent.gemini_gateway import Settings
from nutn_agent.course_recommendation import interest_matches


class CourseRecommendationTests(unittest.TestCase):
    def test_used_up_credits_reach_the_notice_from_both_stages(self):
        depleted = type("ClientError", (Exception,), {"code": 402})("depleted")
        rewritten = SimpleNamespace(text='{"phrases": []}', function_calls=[])
        for answers in ([depleted], [rewritten, depleted]):
            client = SimpleNamespace(close=lambda: None, generate_content=Mock(side_effect=answers))
            client.models = client
            with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                    patch("nutn_agent.gemini_gateway.open_client", return_value=client):
                self.assertIn("預付額度用完", interest_matches("OpenGL", "gemini_enterprise")["notice"])
            self.assertEqual(len(answers), client.generate_content.call_count)

    def test_used_up_credits_are_not_reported_as_an_unsupported_question(self):
        depleted = type("ClientError", (Exception,), {"code": 402})("depleted")
        client = SimpleNamespace(close=lambda: None, generate_content=Mock(side_effect=depleted))
        client.models = client
        from nutn_agent import web
        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=client):
            result = web.answer_question("這門課會很硬嗎適合新手嗎", mode="gemini_enterprise", course_id="computer-graphics")
        self.assertEqual("generation_failed", result["status"])
        self.assertEqual("out_of_credit", result["generation"]["diagnostics"]["category"])
        self.assertEqual(1, result["generation"]["model_requests"])

    def test_validated_rewrite_expands_public_candidates_once(self):
        match = interest_matches("幾何轉換")["matches"][0]
        responses = [SimpleNamespace(text='{"phrases":["幾何轉換"]}'),
                     SimpleNamespace(text=json.dumps({"matches": [{"course_id": match["course_id"],
                         "reason": "課綱列有幾何轉換。", "evidence_locator": match["evidence"][0]["locator"]}]},
                         ensure_ascii=False)),
                     SimpleNamespace(text='{"claims":[{"id":0,"status":"supported","evidence_ids":["reason-0"]}]}')]
        client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_: responses.pop(0)),
                                 close=lambda: None)
        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=client):
            result = interest_matches("zzqxv blorf", "gemini_enterprise")
        self.assertEqual(result["semantic_rewrite"], {"status": "validated", "phrases": ["幾何轉換"]})
        self.assertEqual(result["matches"][0]["course_id"], "computer-graphics")
        self.assertEqual(result["model_requests"], 3)
        self.assertEqual(responses, [])

    def test_unsupported_ranking_reason_falls_back_without_model_explanation(self):
        offline = interest_matches("OpenGL")
        match = offline["matches"][0]
        responses = [SimpleNamespace(text='{"phrases":[]}'),
                     SimpleNamespace(text=json.dumps({"matches": [{"course_id": match["course_id"],
                         "reason": "這門課保證取得證照。", "evidence_locator": match["evidence"][0]["locator"]}]},
                         ensure_ascii=False)),
                     SimpleNamespace(text='{"claims":[{"id":0,"status":"unsupported","evidence_ids":[]}]}')]
        client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_: responses.pop(0)),
                                 close=lambda: None)
        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=client):
            result = interest_matches("OpenGL", "gemini_enterprise")
        self.assertEqual(result["semantic_rewrite"]["status"], "validated")
        self.assertEqual(result["fallback_stage"], "ranking_or_support")
        self.assertEqual(result["model_requests"], 3)
        self.assertEqual(result["matches"][0]["course_id"], match["course_id"])
        self.assertNotIn("explanation", result["matches"][0])
        self.assertIn("沒有模型理由", result["notice"])

    def test_rewrite_outside_public_catalog_falls_back(self):
        client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_: SimpleNamespace(text='{"phrases":["不存在的特殊新課"]}')),
                                 close=lambda: None)
        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=client):
            result = interest_matches("OpenGL", "gemini_enterprise")
        self.assertEqual(result["semantic_rewrite"]["status"], "failed")
        self.assertEqual(result["fallback_stage"], "rewrite")
        self.assertEqual(result["model_requests"], 1)
        self.assertEqual(result["matches"][0]["course_id"], "computer-graphics")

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
        for query in ("", " " * 1601, "x" * 1601, None):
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

            def __init__(self):
                self.call_count = 0

            class Models:
                def generate_content(inner, *, model, contents, config):
                    client.call_count += 1
                    self.assertNotIn('"records":', contents)
                    self.assertEqual(config["response_mime_type"], "application/json")
                    if client.call_count == 1:
                        self.assertIn("OpenGL 幾何轉換", contents)
                        return type("Response", (), {"text": '{"phrases":[]}'})()
                    if client.call_count == 3:
                        return type("Response", (), {"text": json.dumps({"claims": [
                            {"id": 0, "status": "supported", "evidence_ids": ["reason-0"]}
                        ]})})()
                    self.assertIn(course["course_id"], contents)
                    self.assertEqual(config["response_json_schema"]["properties"]["matches"]["maxItems"], 3)
                    return type("Response", (), {
                        "text": response_text,
                        "usage_metadata": type("Usage", (), {"prompt_token_count": 14, "candidates_token_count": 8, "total_token_count": 22})(),
                    })()

            models = Models()

            def close(self):
                self.closed = True

        client = FakeClient()
        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("local-project", "local-project", "local-project")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=client):
            result = interest_matches("OpenGL 幾何轉換", "gemini_enterprise")
        self.assertEqual(result["matches"][0]["course_id"], course["course_id"])
        self.assertEqual(result["matches"][0]["explanation"]["evidence_locator"], locator)
        self.assertEqual(result["usage"]["total_tokens"], 22)
        self.assertEqual(result["semantic_rewrite"]["status"], "validated")
        self.assertEqual(result["semantic_verification"]["claim_count"], 1)
        self.assertEqual(client.call_count, 3)
        self.assertTrue(client.closed)


if __name__ == "__main__":
    unittest.main()
