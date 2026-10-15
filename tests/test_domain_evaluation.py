"""Small grading checks for the public domain evaluation artifact."""

import unittest

from scripts.run_domain_evaluation import _passes, _summary


class DomainEvaluationTests(unittest.TestCase):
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
