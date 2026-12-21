import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from nutn_agent.generation import GenerationError, _validate_generated_answer
from nutn_agent.grounding import SupportError, claims_with_citations, verify_exact_support, verify_support
from nutn_agent.service import run_query


ROOT = Path(__file__).resolve().parents[1]


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


class GroundingTests(unittest.TestCase):
    def test_citation_after_sentence_stays_with_that_sentence_not_next_one(self):
        text = ("課綱主題包含幾何轉換。[cg-topics] "
                "期末成果方面，第 18 週安排 Final Project Demo & Presentation。"
                "[cg-final-project] 補充評量列出期末專題 60%。[cg-final-project]")
        claims, cited = claims_with_citations(text)
        self.assertEqual(len(claims), 3)
        self.assertEqual(cited, [{"cg-topics"}, {"cg-final-project"}, {"cg-final-project"}])
        claims, cited = claims_with_citations("未附引用的句子。下一句有來源。[cg-topics]")
        self.assertEqual(cited, [set(), {"cg-topics"}])

    def test_uncited_sentence_that_only_names_a_gap_is_not_a_claim(self):
        claims, cited = claims_with_citations("評量為作業 50%。[a] 期末具體如何給分，來源未載明。")
        self.assertEqual(["評量為作業 50%。[a]"], claims)
        self.assertEqual([{"a"}], cited)

    def test_a_gap_sentence_carrying_a_number_or_a_long_claim_stays_a_claim(self):
        for extra in ("期末考占 40%，來源未載明。",
                      "期末一定要用 Unity 製作機器手臂模擬與完整的六軸控制介面並上台展示成果，來源未載明。"):
            claims, cited = claims_with_citations(f"評量為作業 50%。[a] {extra}")
            self.assertEqual(2, len(claims), extra)
            self.assertEqual(set(), cited[1])

    def test_exact_public_evidence_requires_every_raw_claim_and_its_own_citation(self):
        evidence = {"a": "課綱沒有指定 18 週作品形式。", "b": "另一門課第 19 週有展演。"}
        exact = verify_exact_support(["課綱沒有指定 18 週作品形式。[a]"], evidence, [{"a"}])
        self.assertEqual(exact, {"status": "supported", "claim_count": 1,
                                 "scope": "raw_model_output", "method": "exact_public_evidence"})
        for claim, cited in (
            ("沒有指定 18 週作品形式。[a]", {"a"}),
            ("課綱有指定 18 週作品形式。[a]", {"a"}),
            ("課綱沒有指定 19 週作品形式。[a]", {"a"}),
            ("課綱沒有指定 18 週作品形式。[b]", {"b"}),
            ("課綱沒有指定 18 週作品形式。[a][b]", {"a", "b"}),
            ("課綱沒有指定 18 週作品形式，保證就業。[a]", {"a"}),
        ):
            with self.subTest(claim=claim):
                self.assertIsNone(verify_exact_support([claim], evidence, [cited]))
        self.assertIsNone(verify_exact_support(["課綱沒有指定 18 週作品形式。[a]", "新增主張。[a]"],
                                               evidence, [{"a"}, {"a"}]))
        self.assertIsNone(verify_exact_support(["課程是必修。[a]"],
                                               {"a": "課程不是必修。"}, [{"a"}]))

    def test_verifier_schema_and_prompt_constrain_each_claim_to_cited_public_evidence(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text=json.dumps({"claims": [
            {"id": 0, "status": "supported", "evidence_ids": ["cg-topics"]},
            {"id": 1, "status": "supported", "evidence_ids": ["cg-final-project"]},
        ]}))
        result = verify_support(client, "fixture", ["圖學主題。", "第18週成果。"],
                                {"cg-topics": "圖學主題。", "cg-final-project": "第18週成果。"},
                                [{"cg-topics"}, {"cg-final-project"}])
        self.assertEqual(result["status"], "supported")
        arguments = client.models.generate_content.call_args.kwargs
        schema = arguments["config"]["response_json_schema"]
        row = schema["properties"]["claims"]["items"]["properties"]
        self.assertEqual(row["id"]["enum"], [0, 1])
        self.assertEqual(set(row["evidence_ids"]["items"]["enum"]),
                         {"cg-topics", "cg-final-project"})
        self.assertEqual(arguments["config"]["response_mime_type"], "application/json")
        prompt_input = json.loads(arguments["contents"].split("\n", 1)[1])
        self.assertEqual(prompt_input["claims"][0]["allowed_evidence_ids"], ["cg-topics"])
        self.assertEqual(prompt_input["claims"][1]["allowed_evidence_ids"], ["cg-final-project"])

    def test_parsed_sdk_object_is_checked_when_text_is_empty(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(
            text="", parsed={"claims": [{"id": 0, "status": "supported", "evidence_ids": ["cg-topics"]}]})
        result = verify_support(client, "fixture", ["圖學主題。"], {"cg-topics": "圖學主題。"},
                                [{"cg-topics"}])
        self.assertEqual(result["claim_count"], 1)

    def test_malformed_verdict_reports_only_bounded_format_details(self):
        row = lambda **changes: {"id": 0, "status": "supported", "evidence_ids": ["cg-topics"], **changes}
        cases = [
            ("{broken", "json_parse", None, None),
            ("[]", "wrong_envelope", None, None),
            ('{"claims":[]}', "row_count", None, "claims"),
            (json.dumps({"claims": [{"id": 0}]}), "row_shape", 0, None),
            (json.dumps({"claims": [row(id=9)]}), "invalid_id", 0, "id"),
            (json.dumps({"claims": [row(evidence_ids=["other"])]}), "invalid_evidence_id", 0, "evidence_ids"),
            (json.dumps({"claims": [row(evidence_ids=["cg-final-project"])]}), "citation_mismatch", 0, "evidence_ids"),
            (json.dumps({"claims": [row(evidence_ids=[])]}), "missing_evidence", 0, "evidence_ids"),
        ]
        for text, reason, index, field in cases:
            client = Mock()
            client.models.generate_content.return_value = SimpleNamespace(text=text)
            with self.subTest(reason=reason), self.assertRaises(SupportError) as caught:
                verify_support(client, "fixture", ["私有敘述不得寫入診斷。"],
                               {"cg-topics": "公開課綱。", "cg-final-project": "公開專題。"},
                               [{"cg-topics"}])
            self.assertEqual(caught.exception.code, "format_invalid")
            self.assertEqual(caught.exception.verification["format_reason"], reason)
            self.assertEqual(caught.exception.verification.get("row_index"), index)
            self.assertEqual(caught.exception.verification.get("field"), field)
            self.assertNotIn("私有敘述", json.dumps(caught.exception.verification, ensure_ascii=False))

    def test_unsupported_or_uncertain_verdict_still_fails_closed(self):
        for status in ("unsupported", "uncertain"):
            client = Mock()
            client.models.generate_content.return_value = SimpleNamespace(text=json.dumps({"claims": [
                {"id": 0, "status": status, "evidence_ids": ["cg-topics"]},
            ]}))
            with self.subTest(status=status), self.assertRaises(SupportError) as caught:
                verify_support(client, "fixture", ["保證就業。"], {"cg-topics": "圖學主題。"},
                               [{"cg-topics"}])
            self.assertEqual(caught.exception.code, "semantic_rejected")
            self.assertEqual(caught.exception.verification[status], 1)
            self.assertEqual(caught.exception.verification[f"{status}_ids"], [0])

    def test_model_cannot_mark_multi_cited_claim_supported_with_only_one_source(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text=json.dumps({"claims": [
            {"id": 0, "status": "supported", "evidence_ids": ["cg-topics"]},
        ]}))
        with self.assertRaises(SupportError) as caught:
            verify_support(client, "fixture", ["同時引用兩段的句子。"],
                           {"cg-topics": "公開主題。", "cg-final-project": "公開專題。"},
                           [{"cg-topics", "cg-final-project"}])
        self.assertEqual(caught.exception.verification["format_reason"], "citation_mismatch")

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
