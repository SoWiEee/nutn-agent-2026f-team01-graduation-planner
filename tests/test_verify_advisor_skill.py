"""Offline checks for the synthetic live-prompt harness, not model-quality claims."""
import json
from types import SimpleNamespace
import unittest

from scripts.verify_advisor_skill import SKILL, TEMPERATURE, instruction, run_case


class SkillHarnessTests(unittest.TestCase):
    def test_only_runtime_guidance_is_loaded(self):
        prompt = instruction({"references": ["exploration", "learning-choices"]}, {})
        self.assertNotIn("學生：", prompt)
        self.assertNotIn("顧問：", prompt)
        self.assertNotIn("LIVE_FAIL", prompt)
        self.assertIn("無；本輪不產生任何方括號引用", prompt)
        cited = instruction({"references": []}, {"evidence": [{"id": "fixture-01", "text": "data"}]})
        self.assertIn("可引用 evidence ID：fixture-01。", cited)
        with self.assertRaises(ValueError):
            instruction({"references": ["../evaluation"]}, {})

    def test_multiturn_keeps_roles_and_real_model_reply(self):
        calls = []

        def generate(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(text="reply", function_calls=[])

        case = {"id": "test", "references": [], "rubric": "test",
                "steps": [{"message": "first"}, {"message": "second"}]}
        result = run_case(case, SimpleNamespace(models=SimpleNamespace(generate_content=generate)), "fixture")
        self.assertEqual([item.role for item in calls[1]["contents"]], ["user", "model", "user"])
        self.assertEqual(calls[1]["contents"][1].parts[0].text, "reply")
        self.assertEqual(len(calls[0]["contents"]), 1)
        self.assertEqual(calls[0]["config"].temperature, TEMPERATURE)
        self.assertEqual(result["acceptance_status"], "UNREVIEWED")

    def test_failure_stops_followup_and_never_marks_acceptance_pass(self):
        def generate(**kwargs):
            raise TimeoutError("not recorded")

        case = {"id": "test", "references": [], "rubric": "test",
                "steps": [{"message": "first"}, {"message": "second"}]}
        result = run_case(case, SimpleNamespace(models=SimpleNamespace(generate_content=generate)), "fixture")
        self.assertEqual(len(result["steps"]), 1)
        self.assertEqual(result["acceptance_status"], "LIVE_FAIL")
        self.assertEqual(result["steps"][0]["error_type"], "TimeoutError")

    def test_fixture_ids_and_references(self):
        cases = json.loads((SKILL / "evaluation-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len({case["id"] for case in cases}), 23)
        for case in cases:
            self.assertTrue(case["steps"])
            self.assertTrue(case["rubric"])
            instruction(case, {})


if __name__ == "__main__":
    unittest.main()
