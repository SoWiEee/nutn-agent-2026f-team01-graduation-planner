"""Semantic fallback stays inside the selected course and preserves the user's question."""
import unittest
from unittest.mock import patch

from nutn_agent import web


class SemanticQuestionWorkflowTests(unittest.TestCase):
    def test_colloquial_question_uses_bounded_fallback_then_normal_evidence_gate(self):
        question = "上完這門能搞出啥玩意"
        with patch.object(web, "rewrite_question", return_value={
                "phrases": ["期末專題展示與簡報"], "aspects": ["final_outcome"], "model_requests": 1,
        }) as rewrite, patch.object(web, "generate", return_value={
                "answer": "synthetic source-supported answer", "mode": "gemini_enterprise",
                "llm_actually_called": True, "model_requests": 2,
        }) as generate:
            result = web.answer_question(question, mode="gemini_enterprise")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["orchestration"]["model_requests"], 3)
        self.assertEqual(generate.call_args.args[0]["query"], question)
        corpus, registry, _ = web.load_data()
        ids = {source["source_id"] for source in registry["sources"]
               if source.get("course_id") == "computer-graphics" and source.get("status") == "active_for_fixture"}
        self.assertEqual(rewrite.call_args.args[1], [
            chunk["text"] for chunk in web.with_current(corpus, registry)["chunks"] if chunk["source_id"] in ids])

    def test_failed_or_out_of_scope_rewrite_stops_without_answer_generation(self):
        with patch.object(web, "rewrite_question", return_value={
                "phrases": [], "aspects": [], "model_requests": 1,
        }), patch.object(web, "generate") as generate:
            result = web.answer_question("其他不明需求", mode="gemini_enterprise")
        self.assertEqual(result["status"], "unsupported")
        self.assertEqual(result["orchestration"]["model_requests"], 1)
        generate.assert_not_called()

    def test_offline_never_uses_model_fallback(self):
        with patch.object(web, "rewrite_question") as rewrite:
            result = web.answer_question("上完這門能搞出啥玩意", mode="offline")
        self.assertEqual(result["status"], "unsupported")
        self.assertEqual(result["orchestration"]["model_requests"], 0)
        rewrite.assert_not_called()


if __name__ == "__main__":
    unittest.main()
