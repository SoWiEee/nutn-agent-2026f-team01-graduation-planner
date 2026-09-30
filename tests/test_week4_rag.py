import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from nutn_agent.generation import generate
from nutn_agent.service import run_query


ROOT = Path(__file__).resolve().parents[1]


class FakeHttpResponse:
    status = 200

    def __init__(self, payload: dict) -> None:
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def read(self) -> bytes:
        return self.payload


def load(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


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

    def test_live_gemini_uses_server_side_key_header(self) -> None:
        payload = {
            "candidates": [{
                "content": {"parts": [{"text": "OpenGL 是課程目標之一。[cg-overview]"}]},
                "finishReason": "STOP",
            }],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 8, "totalTokenCount": 20},
        }
        result = self.results["RAG-Q01-normal"]
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "unit-test-key"}),
            patch(
                "nutn_agent.generation.urllib.request.urlopen",
                return_value=FakeHttpResponse(payload),
            ) as urlopen,
        ):
            response = generate(result, self.corpus, "gemini_live")

        request = urlopen.call_args.args[0]
        headers = {name.lower(): value for name, value in request.header_items()}
        self.assertEqual("unit-test-key", headers["x-goog-api-key"])
        self.assertNotIn("unit-test-key", request.data.decode("utf-8"))
        self.assertTrue(response["llm_actually_called"])
        self.assertEqual("gemini-3.5-flash-lite", response["model"])
        self.assertEqual([], response["citation_validation"]["unsupported_citation_ids"])
        self.assertEqual(20, response["usage"]["total_tokens"])

    def test_no_answer_does_not_load_or_call_gemini(self) -> None:
        result = self.results["RAG-Q03-no-answer"]
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("nutn_agent.generation.urllib.request.urlopen") as urlopen,
        ):
            response = generate(result, self.corpus, "gemini_live")
        urlopen.assert_not_called()
        self.assertFalse(response["llm_actually_called"])
        self.assertEqual("not_called_evidence_gate", response["provider_call_state"])


if __name__ == "__main__":
    unittest.main()
