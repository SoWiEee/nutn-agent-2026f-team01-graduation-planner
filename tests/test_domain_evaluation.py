"""Small grading checks for the public domain evaluation artifact."""

import unittest
from unittest.mock import patch

from scripts.run_domain_evaluation import _passes, _summary, evaluate_queries


class DomainEvaluationTests(unittest.TestCase):
    def test_live_failure_is_retained_without_skipping_other_cases(self):
        live_calls = []

        def answer(question, *, course_id, executor, mode="offline"):
            live = mode == "gemini_enterprise"
            if live:
                live_calls.append(executor)
            failed = live and len(live_calls) == 1
            return {
                "status": "generation_failed" if failed else "answered", "answer": None if failed else "fixture",
                "reason": "synthetic provider failure" if failed else None,
                "retrieval": {"total": 1, "selected_context": ["a"], "citations": [{"chunk_id": "a"}]},
                "generation": {"mode": mode, "fact_coverage": "1/1", "unsupported_numeric_claims": [],
                               "provider_call_state": "api_call_succeeded",
                               "citation_validation": {"all_cited_ids_are_selected_evidence": True}},
                "orchestration": {"run_id": "fixture", "executor": executor, "elapsed_ms": 1,
                                  "model_requests": 2 if live else 0, "retries": 0},
            }

        cases = [{"case_id": name, "course_id": name, "query": "fixture", "acceptable_chunk_ids": ["a"],
                  "required_aspects": ["topics"], "should_abstain": False} for name in ("one", "two")]
        corpus = {"chunks": [{"chunk_id": "a", "supported_aspects": ["topics"]}]}
        with patch("scripts.run_domain_evaluation.run_query", return_value={
            "trace": {"attempts": [{"candidate_chunk_ids": ["a"]}]}
        }), patch("scripts.run_domain_evaluation.answer_question", side_effect=answer):
            _, rows, requests = evaluate_queries(cases, corpus, {}, live=True)
        self.assertEqual(live_calls, ["manual", "langgraph", "manual", "langgraph"])
        self.assertEqual([row["expectation_passed"] for row in rows], [False, True, True, True])
        self.assertEqual(rows[0]["reason"], "synthetic provider failure")
        self.assertEqual(requests, 8)

    def test_grounding_rejects_citation_outside_selected_context(self):
        response = {
            "status": "answered", "answer": "fixture",
            "retrieval": {"total": 1, "selected_context": ["allowed"],
                          "citations": [{"chunk_id": "unselected"}]},
            "generation": {"mode": "offline", "fact_coverage": "1/1", "unsupported_numeric_claims": []},
            "orchestration": {"run_id": "fixture", "executor": "manual", "elapsed_ms": 1,
                              "model_requests": 0, "retries": 0},
        }
        summary = _summary(response)
        self.assertEqual("not_grounded", summary["grounded_status"])
        self.assertFalse(_passes({"should_abstain": False}, response, summary))

    def test_abstention_needs_empty_answer_and_no_model_request(self):
        response = {"status": "insufficient_evidence", "answer": None}
        summary = {"model_requests": 0}
        self.assertTrue(_passes({"should_abstain": True}, response, summary))
        self.assertFalse(_passes({"should_abstain": True}, {**response, "answer": "guess"}, summary))
        self.assertFalse(_passes({"should_abstain": True}, response, {"model_requests": 1}))


if __name__ == "__main__":
    unittest.main()
