import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nutn_agent.generation import GenerationError, generate
from nutn_agent.grounding import claims_from_text
from nutn_agent.retrieval import retrieve
from nutn_agent.service import run_query


ROOT = Path(__file__).resolve().parents[1]


def load(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def support_response(answer: str, evidence_ids: str | list[str]) -> SimpleNamespace:
    ids = [evidence_ids] * len(claims_from_text(answer)) if isinstance(evidence_ids, str) else evidence_ids
    return SimpleNamespace(text=json.dumps({"claims": [
        {"id": index, "status": "supported", "evidence_ids": [ids[index]]}
        for index, _ in enumerate(claims_from_text(answer))
    ]}))


class Week4RagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = load("data/corpus.json")
        cls.registry = load("data/source_registry.json")
        cls.evaluation = load("eval/fixed_queries.json")
        cls.results = {
            case["case_id"]: run_query(case, cls.corpus, cls.registry, cls.evaluation["top_k"])
            for case in cls.evaluation["queries"]
        }

    def test_answerable_queries_have_required_aspect_evidence(self) -> None:
        for case in self.evaluation["queries"][:2]:
            with self.subTest(case=case["case_id"]):
                result = self.results[case["case_id"]]
                self.assertTrue(result["can_answer"])
                self.assertEqual([], result["missing_aspects"])
                self.assertTrue(result["citations"])

    def test_no_answer_abstains_without_citation_or_generation(self) -> None:
        result = self.results["RAG-Q03-no-answer"]
        self.assertFalse(result["can_answer"])
        self.assertEqual("MISSING_REQUIRED_ASPECT", result["failure_code"])
        self.assertEqual([], result["citations"])
        self.assertEqual([], result["selected_context"])
        generated = generate(result, self.corpus, "gemini_fixture")
        self.assertIsNone(generated["answer"])
        self.assertFalse(generated["llm_actually_called"])
        self.assertEqual("not_called_evidence_gate", generated["provider_call_state"])

    def test_generator_paths_use_same_frozen_evidence_and_citations(self) -> None:
        result = self.results["RAG-Q01-normal"]
        frozen_evidence = list(result["selected_context"])
        offline = generate(result, self.corpus, "offline")
        fixture = generate(result, self.corpus, "gemini_fixture")
        self.assertEqual(frozen_evidence, offline["selected_evidence"])
        self.assertEqual(offline["selected_evidence"], fixture["selected_evidence"])
        self.assertEqual(offline["citations"], fixture["citations"])
        self.assertEqual("3/3", fixture["fact_coverage"])
        self.assertEqual([], fixture["unsupported_numeric_claims"])
        self.assertFalse(offline["llm_actually_called"])
        self.assertFalse(fixture["llm_actually_called"])

    def test_withdrawn_source_is_filtered_before_retrieval(self) -> None:
        registry = load("data/source_registry.json")
        registry["sources"][0]["status"] = "withdrawn"
        result = run_query(self.evaluation["queries"][0], self.corpus, registry)
        self.assertFalse(result["can_answer"])
        self.assertEqual("MISSING_REQUIRED_ASPECT", result["failure_code"])
        self.assertEqual([], result["citations"])
        self.assertEqual([], result["candidate_chunks"])

    def test_lexical_rrf_fusion_returns_only_requested_top_k(self) -> None:
        query = self.evaluation["queries"][0]["query"]
        rows = retrieve(query, self.corpus["chunks"], top_k=2)

        self.assertEqual(2, len(rows))
        for row in rows:
            with self.subTest(chunk_id=row["chunk_id"]):
                self.assertIn("tfidf_cosine_score", row)
                self.assertNotIn("dense_stub_score", row)
                expected_rrf = sum(
                    1 / (60 + rank)
                    for rank in (row["bm25_rank"], row["tfidf_rank"])
                    if rank is not None
                )
                self.assertAlmostEqual(expected_rrf, row["rrf_score"], places=8)

    def test_unmatched_query_has_no_retrieval_candidates(self) -> None:
        rows = retrieve("qzxv9876", self.corpus["chunks"], top_k=3)

        self.assertEqual([], rows)

    def test_live_gemini_uses_agent_platform_adc_client(self) -> None:
        result = self.results["RAG-Q01-normal"]
        response = SimpleNamespace(
            text="OpenGL 是課程目標之一。[cg-overview]",
            usage_metadata=SimpleNamespace(
                prompt_token_count=12,
                candidates_token_count=8,
                total_token_count=20,
            ),
        )
        client = Mock()
        client.models.generate_content.side_effect = [response, support_response(response.text, "cg-overview")]
        with (
            patch.dict(os.environ, {
                "GEMINI_API_KEY": "must-not-be-used",
                "GOOGLE_CLOUD_PROJECT": "test-project",
                "GOOGLE_CLOUD_LOCATION": "global",
                "GEMINI_MODEL": "gemini-3.5-flash-lite",
            }),
            patch(
                "nutn_agent.generation._create_agent_platform_client",
                return_value=client,
            ) as create_client,
        ):
            response = generate(result, self.corpus, "gemini_live")

        create_client.assert_called_once_with("test-project", "global")
        self.assertEqual(client.models.generate_content.call_count, 2)
        self.assertEqual("gemini-3.5-flash-lite", client.models.generate_content.call_args_list[0].kwargs["model"])
        client.close.assert_called_once()
        self.assertTrue(response["llm_actually_called"])
        self.assertEqual("Google Gemini Enterprise Agent Platform", response["provider"])
        self.assertEqual("gemini_live", response["mode"])
        self.assertEqual([], response["citation_validation"]["unsupported_citation_ids"])
        self.assertEqual(20, response["usage"]["total_tokens"])
        self.assertEqual("3/3", response["fact_coverage"])
        self.assertEqual("supported", response["semantic_verification"]["status"])
        self.assertEqual(response["model_requests"], 2)

    def test_live_answer_with_valid_citation_but_unsupported_claim_is_rejected(self) -> None:
        result = self.results["RAG-Q01-normal"]
        client = Mock()
        client.models.generate_content.side_effect = [
            SimpleNamespace(text="這門課保證取得證照。[cg-overview]", usage_metadata=None),
            SimpleNamespace(text='{"claims":[{"id":0,"status":"unsupported","evidence_ids":[]}]}'),
        ]
        with (
            patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "test-project", "GEMINI_MODEL": "fixture"}),
            patch("nutn_agent.generation._create_agent_platform_client", return_value=client),
            self.assertRaises(GenerationError) as caught,
        ):
            generate(result, self.corpus, "gemini_live")
        self.assertTrue(caught.exception.request_sent)
        self.assertEqual(caught.exception.model_requests, 2)
        self.assertEqual(caught.exception.retries, 0)
        self.assertEqual(caught.exception.diagnostics["category"], "semantic_rejected")
        self.assertEqual(caught.exception.diagnostics["verification"]["unsupported"], 1)
        self.assertEqual(client.models.generate_content.call_count, 2)

    def test_transient_generation_and_verification_each_retry_once(self) -> None:
        result = self.results["RAG-Q01-normal"]
        answer = SimpleNamespace(text="OpenGL 是課程目標之一。[cg-overview]", usage_metadata=None)
        client = Mock()
        client.models.generate_content.side_effect = [
            TimeoutError("temporary"), answer, TimeoutError("temporary"),
            support_response(answer.text, "cg-overview"),
        ]
        with (patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "test-project"}),
              patch("nutn_agent.generation._create_agent_platform_client", return_value=client),
              patch("nutn_agent.generation.sleep") as sleep):
            generated = generate(result, self.corpus, "gemini_live")
        self.assertEqual((generated["model_requests"], generated["retries"]), (4, 2))
        self.assertEqual(generated["semantic_verification"]["status"], "supported")
        self.assertEqual(client.models.generate_content.call_count, 4)
        self.assertEqual(client.models.generate_content.call_args_list[2].kwargs,
                         client.models.generate_content.call_args_list[3].kwargs)
        self.assertEqual(sleep.call_count, 2)

    def test_transient_verifier_exhaustion_does_not_regenerate_or_publish_answer(self) -> None:
        class TemporaryProviderError(Exception):
            code = 503

        result = self.results["RAG-Q01-normal"]
        answer = SimpleNamespace(text="OpenGL 是課程目標之一。[cg-overview]", usage_metadata=None)
        client = Mock()
        client.models.generate_content.side_effect = [answer, TemporaryProviderError(), TemporaryProviderError()]
        with (patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "test-project"}),
              patch("nutn_agent.generation._create_agent_platform_client", return_value=client),
              patch("nutn_agent.generation.sleep"),
              self.assertRaises(GenerationError) as caught):
            generate(result, self.corpus, "gemini_live")
        error = caught.exception
        self.assertEqual((error.model_requests, error.retries), (3, 1))
        self.assertEqual(error.diagnostics["stage"], "semantic_verification")
        self.assertEqual(error.diagnostics["category"], "temporary_service")
        self.assertEqual(error.diagnostics["provider_code"], 503)
        self.assertEqual(client.models.generate_content.call_count, 3)

    def test_configuration_error_and_malformed_verdict_do_not_retry(self) -> None:
        class AccessDenied(Exception):
            code = 403

        result = self.results["RAG-Q01-normal"]
        for responses, calls, category in (
            ([AccessDenied()], 1, "configuration"),
            ([SimpleNamespace(text="OpenGL 是課程目標之一。[cg-overview]", usage_metadata=None),
              SimpleNamespace(text='{"claims":[]}')], 2, "format_invalid"),
        ):
            client = Mock()
            client.models.generate_content.side_effect = responses
            with (self.subTest(category=category),
                  patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "test-project"}),
                  patch("nutn_agent.generation._create_agent_platform_client", return_value=client),
                  patch("nutn_agent.generation.sleep") as sleep,
                  self.assertRaises(GenerationError) as caught):
                generate(result, self.corpus, "gemini_live")
            self.assertEqual(caught.exception.diagnostics["category"], category)
            self.assertEqual(caught.exception.model_requests, calls)
            self.assertEqual(caught.exception.retries, 0)
            self.assertEqual(client.models.generate_content.call_count, calls)
            sleep.assert_not_called()

    def test_source_named_intro_does_not_block_supported_answer(self) -> None:
        result = self.results["RAG-Q01-normal"]
        client = Mock()
        client.models.generate_content.side_effect = [
            SimpleNamespace(text=("根據提供的課綱證據，計算機圖學的相關資訊如下：\n\n"
                                  "OpenGL 是課程目標之一。[cg-overview]"), usage_metadata=None),
            SimpleNamespace(text='{"claims":[{"id":0,"status":"supported","evidence_ids":["cg-overview"]}]}'),
        ]
        with (
            patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "test-project", "GEMINI_MODEL": "fixture"}),
            patch("nutn_agent.generation._create_agent_platform_client", return_value=client),
        ):
            response = generate(result, self.corpus, "gemini_live")
        self.assertEqual(response["semantic_verification"]["claim_count"], 1)
        self.assertEqual(response["model_requests"], 2)

    def test_live_answer_completes_missing_required_fact_from_evidence(self) -> None:
        result = self.results["RAG-Q01-normal"]
        expected_claim = self.corpus["chunks"][0]["claims"]["course_approach"]
        response = SimpleNamespace(
            text=(
                "課程目標以 OpenGL 學習電腦圖學的基本概念與演算法。"
                "[cg-topics]\n"
                "課綱列出幾何轉換、二維與三維圖形、曲線與曲面、物件表示、"
                "可見面判定，以及色彩、亮度與陰影等主題。[cg-topics]\n"
                "第 18 週安排期末專題展示與簡報；課綱沒有指定專題必須做成哪一種作品。"
                "[cg-final-project]"
            ),
            usage_metadata=SimpleNamespace(
                prompt_token_count=30,
                candidates_token_count=25,
                total_token_count=55,
            ),
        )
        client = Mock()
        client.models.generate_content.side_effect = [response, support_response(
            response.text, ["cg-topics", "cg-topics", "cg-final-project"])]
        with (
            patch.dict(os.environ, {
                "GOOGLE_CLOUD_PROJECT": "test-project",
                "GOOGLE_CLOUD_LOCATION": "global",
                "GEMINI_MODEL": "gemini-3.5-flash-lite",
            }),
            patch(
                "nutn_agent.generation._create_agent_platform_client",
                return_value=client,
            ),
        ):
            response = generate(result, self.corpus, "gemini_live")

        self.assertEqual(
            "2/3", response["answer_coverage_before_completion"]["fact_coverage"]
        )
        self.assertEqual(
            ["course_approach"],
            response["answer_coverage_before_completion"]["missing_aspects"],
        )
        self.assertTrue(response["answer_completion"]["applied"])
        self.assertEqual(["course_approach"], response["answer_completion"]["completed_aspects"])
        self.assertEqual(["cg-overview"], response["answer_completion"]["source_chunk_ids"])
        self.assertEqual("3/3", response["fact_coverage"])
        self.assertIn(expected_claim, response["answer"])
        self.assertIn("[cg-overview]", response["answer"])
        self.assertTrue(response["citation_validation"]["all_cited_ids_are_selected_evidence"])
        self.assertEqual([], response["unsupported_numeric_claims"])
        self.assertFalse(response["answer_completion"]["host_supplements_semantically_checked"])

    def test_no_answer_does_not_load_or_call_gemini(self) -> None:
        result = self.results["RAG-Q03-no-answer"]
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("nutn_agent.generation._create_agent_platform_client") as create_client,
        ):
            response = generate(result, self.corpus, "gemini_live")
        create_client.assert_not_called()
        self.assertFalse(response["llm_actually_called"])
        self.assertEqual("not_called_evidence_gate", response["provider_call_state"])


if __name__ == "__main__":
    unittest.main()
