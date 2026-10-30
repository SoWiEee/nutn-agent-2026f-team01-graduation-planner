import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from nutn_agent.generation import GenerationError, _validate_generated_answer
from nutn_agent.grounding import SupportError, claims_with_citations, verify_support
from nutn_agent.service import run_query


ROOT = Path(__file__).resolve().parents[1]


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


class GroundingTests(unittest.TestCase):
    def test_uncertain_malformed_and_provider_failure_never_verify_claim(self):
        for outcome in (
            SimpleNamespace(text='{"claims":[{"id":0,"status":"uncertain","evidence_ids":["cg-overview"]}]}'),
            SimpleNamespace(text='{"claims":[{"id":0,"status":"supported","evidence_ids":[]}]}'),
            RuntimeError("provider failed"),
        ):
            client = Mock()
            client.models.generate_content.side_effect = outcome if isinstance(outcome, Exception) else None
            if not isinstance(outcome, Exception):
                client.models.generate_content.return_value = outcome
            with self.subTest(outcome=outcome), self.assertRaises((SupportError, RuntimeError)):
                verify_support(client, "fixture", ["保證就業。"], {"cg-overview": "OpenGL 是課程目標之一。"}, [{"cg-overview"}])

    def test_only_source_named_nonfactual_intro_is_excluded_from_claims(self):
        answer = ("根據提供的課綱證據，計算機圖學的相關資訊如下：\n\n"
                  "OpenGL 是課程目標之一。[cg-overview]")
        claims, cited = claims_with_citations(answer, ["計算機圖學以 OpenGL 為課程內容。"])
        self.assertEqual(len(claims), 1)
        self.assertEqual(cited, [{"cg-overview"}])
        claims, cited = claims_with_citations(
            "根據提供的課綱證據，保證就業的相關資訊如下：\nOpenGL。[cg-overview]",
            ["計算機圖學以 OpenGL 為課程內容。"])
        self.assertEqual(len(claims), 2)
        self.assertEqual(cited[0], set())

    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = load("data/corpus.json")
        cls.registry = load("data/source_registry.json")
        cls.case = load("eval/fixed_queries.json")["queries"][0]

    def validate(self, answer: str, *, result: dict | None = None, corpus: dict | None = None) -> dict:
        return _validate_generated_answer(
            result=result or run_query(self.case, self.corpus, self.registry, 3),
            corpus=corpus or self.corpus,
            model="test-model",
            answer=answer,
            provider="test-provider",
            mode="gemini_live",
            usage={},
            http_status=None,
        )

    def test_unsupported_citation_fails_closed_after_provider_call(self) -> None:
        with self.assertRaises(GenerationError) as caught:
            self.validate("OpenGL 是課程目標之一。[cg-overview] [ds-overview]")
        self.assertTrue(caught.exception.request_sent)

    def test_unsupported_number_fails_closed_after_provider_call(self) -> None:
        with self.assertRaises(GenerationError) as caught:
            self.validate("期末專題要做 99 個模型。[cg-final-project]")
        self.assertTrue(caught.exception.request_sent)

    def test_citation_digits_numbered_bullet_and_3d_do_not_create_numeric_claims(self) -> None:
        corpus = copy.deepcopy(self.corpus)
        next(chunk for chunk in corpus["chunks"] if chunk["chunk_id"] == "cg-overview")["chunk_id"] = "cg-overview-1151"
        result = run_query(self.case, corpus, self.registry, 3)
        response = self.validate(
            "1. OpenGL 是課程目標之一，涵蓋 3D 圖學。[cg-overview-1151]",
            result=result,
            corpus=corpus,
        )
        self.assertEqual([], response["unsupported_numeric_claims"])
        self.assertIn("cg-overview-1151", response["citation_validation"]["cited_chunk_ids"])

    def test_one_bounded_retry_recovers_missing_aspect_in_same_course(self) -> None:
        case = {
            "case_id": "retry",
            "course_id": "data-structures",
            "query": "資料結構的先修課程與主要單元是什麼？",
            "required_aspects": ["prerequisites", "course_topics"],
        }
        result = run_query(case, self.corpus, self.registry, top_k=1)
        self.assertTrue(result["can_answer"])
        self.assertEqual([1, 2], [attempt["top_k"] for attempt in result["trace"]["attempts"]])
        self.assertEqual(["course_topics"], result["trace"]["attempts"][0]["missing_aspects"])
        self.assertEqual("required_aspects_covered", result["trace"]["stop_reason"])
        self.assertEqual({"ds-overview", "ds-topics"}, set(result["selected_context"]))
        self.assertTrue(all(row["source_id"] == "nutn-csie-ds-1151" for row in result["candidate_chunks"]))

    def test_retry_stops_without_cross_course_evidence(self) -> None:
        case = {
            "case_id": "wrong-course",
            "course_id": "operating-systems",
            "query": "資料結構的小考與程式作業佔成績多少？",
            "required_aspects": ["assessment"],
        }
        result = run_query(case, self.corpus, self.registry, top_k=1)
        self.assertFalse(result["can_answer"])
        self.assertLessEqual(len(result["trace"]["attempts"]), 2)
        self.assertEqual("expanded_retrieval_exhausted", result["trace"]["stop_reason"])
        self.assertEqual([], result["selected_context"])
        self.assertTrue(all(row["source_id"] == "nutn-csie-os-1151" for row in result["candidate_chunks"]))


if __name__ == "__main__":
    unittest.main()
