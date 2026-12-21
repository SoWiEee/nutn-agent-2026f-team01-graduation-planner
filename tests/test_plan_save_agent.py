import os
import tempfile
import unittest
from types import SimpleNamespace

from fastapi.testclient import TestClient

from nutn_agent import plan_save_agent

PLAN = {"title": "我的修課計畫", "term_count": 4, "course_count": 20, "update": False}


class FakeClient:
    def __init__(self, name, args):
        self.calls = []
        self.models = SimpleNamespace(generate_content=self._generate)
        self.reply = SimpleNamespace(function_calls=[SimpleNamespace(name=name, args=args)])

    def _generate(self, **kwargs):
        self.calls.append(kwargs)
        return self.reply

    def close(self):
        pass


class PlanSaveAgentTests(unittest.TestCase):
    def setUp(self):
        self.audit = tempfile.TemporaryDirectory()
        self.previous = os.environ.get("NUTN_SAFETY_AUDIT_PATH")
        os.environ["NUTN_SAFETY_AUDIT_PATH"] = os.path.join(self.audit.name, "audit.jsonl")

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("NUTN_SAFETY_AUDIT_PATH", None)
        else:
            os.environ["NUTN_SAFETY_AUDIT_PATH"] = self.previous
        self.audit.cleanup()

    def test_gemini_proposes_the_save_tool_and_sees_only_counts_and_title(self):
        client = FakeClient("save_semester_plan", {"title": "機器人方向"})
        result = plan_save_agent.propose("把目前的計畫保存起來，叫機器人方向", PLAN,
                                         gemini_enabled=True, client_factory=lambda: client)
        self.assertEqual(result["status"], "pending_approval")
        self.assertEqual(result["title"], "機器人方向")
        self.assertEqual(result["tool_call"], {"name": "save_semester_plan", "fields": ["title"],
                                               "source": "gemini"})
        sent = client.calls[0]["contents"][0].parts[0].text
        self.assertIn("course_count", sent)
        self.assertNotIn("assignments", sent)

    def test_a_decline_or_bad_title_is_never_a_proposal(self):
        for name, args in (("decline", {"reason": "not a save"}),
                           ("save_semester_plan", {"title": "   "})):
            result = plan_save_agent.propose("計畫存起來", PLAN, gemini_enabled=True,
                                             client_factory=lambda: FakeClient(name, args))
            self.assertEqual(result["status"], "declined")
            self.assertNotIn("title", result)

    def test_local_mode_uses_a_fixed_rule_without_gemini(self):
        result = plan_save_agent.propose("幫我把計畫保存，命名為「下學期草稿」", PLAN, gemini_enabled=False,
                                         client_factory=lambda: self.fail("Gemini must not run"))
        self.assertEqual((result["status"], result["title"], result["tool_call"]["source"]),
                         ("pending_approval", "下學期草稿", "local_rule"))
        self.assertEqual(result["model_requests"], 0)

    def test_invalid_plan_summary_is_rejected(self):
        with self.assertRaises(ValueError):
            plan_save_agent.propose("保存計畫", {**PLAN, "term_count": 0}, gemini_enabled=False)

    def test_endpoint_accepts_only_the_expected_fields_and_writes_nothing(self):
        from nutn_agent.web import app
        client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}
        ok = client.post("/api/agent/plan-save", headers=headers,
                         json={"message": "保存計畫", "plan": PLAN, "gemini_enabled": False})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["status"], "pending_approval")
        bad = client.post("/api/agent/plan-save", headers=headers,
                          json={"message": "保存計畫", "plan": PLAN, "gemini_enabled": False, "x": 1})
        self.assertEqual(bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
