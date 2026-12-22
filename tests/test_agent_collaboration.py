"""Security and behavior checks for read-only Agent collaboration."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.agent_collaboration import discuss_task, plan_edit
from nutn_agent.generation import GenerationError
from nutn_agent.study_tasks import StudyTaskStore
from nutn_agent.web import app


class AgentCollaborationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        factory = lambda: StudyTaskStore(Path(directory.name) / "tasks.json")
        override = patch("nutn_agent.web.StudyTaskStore", side_effect=factory)
        override.start()
        self.addCleanup(override.stop)
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}

    def test_plan_edit_uses_only_question_and_requires_literal_course_and_target(self):
        prompt = "把計算機圖學移到115-2"
        with patch("nutn_agent.agent_collaboration._generate", return_value=json.dumps({
            "action": "move", "course": "計算機圖學", "target": "115-2",
        })) as generate:
            response = self.client.post("/api/agent/plan-edit", headers=self.headers, json={"question": prompt, "gemini_enabled": True})
        self.assertEqual(200, response.status_code)
        self.assertEqual("move", response.json()["action"])
        self.assertEqual(prompt, generate.call_args.args[0])
        with patch("nutn_agent.agent_collaboration._generate", return_value=json.dumps({
            "action": "move", "course": "不存在的課", "target": "115-2",
        })):
            self.assertEqual("clarify", plan_edit(prompt, gemini_enabled=True)["action"])
        with patch("nutn_agent.agent_collaboration._generate") as generate:
            self.assertEqual("clarify", plan_edit("不要把計算機圖學移到115-2", gemini_enabled=True)["action"])
            generate.assert_not_called()

    def test_unschedule_intent_and_negated_changes(self):
        result = {"action": "unschedule", "course": "計算機圖學", "target": ""}
        for prompt in ("計算機圖學暫不安排", "計算機圖學取消安排"):
            with self.subTest(prompt=prompt), patch(
                "nutn_agent.agent_collaboration._generate", return_value=json.dumps(result)
            ) as generate:
                self.assertEqual(result, plan_edit(prompt, gemini_enabled=True))
                generate.assert_called_once()
        for prompt in ("不要取消安排計算機圖學", "計算機圖學不要暫不安排", "不要把圖學移到下學期"):
            with self.subTest(prompt=prompt), patch("nutn_agent.agent_collaboration._generate") as generate:
                self.assertEqual("clarify", plan_edit(prompt, gemini_enabled=True)["action"])
                generate.assert_not_called()
        with patch("nutn_agent.agent_collaboration._generate", return_value=json.dumps(result)):
            self.assertEqual("clarify", plan_edit("那門課暫不安排", gemini_enabled=True)["action"])

    def test_task_opt_in_allowlist_and_revision(self):
        made = self.client.post("/api/study-tasks", headers=self.headers, json={
            "kind": "exploratory", "title": "私人標題", "goal": "圖學方向", "selected_course_ids": [],
            "proposed_priority": "required_first",
        })
        self.assertEqual(200, made.status_code, made.text)
        task = made.json()
        payload = {"task_id": task["id"], "expected_revision": task["revision"],
                   "consent": True, "question": "上次要做什麼？"}
        with patch("nutn_agent.agent_collaboration._generate", side_effect=["先讀課綱", '{"verdict": "safe"}']) as generate:
            blocked = self.client.post("/api/agent/task-discuss", headers=self.headers,
                                       json={**payload, "consent": False})
            stale = self.client.post("/api/agent/task-discuss", headers=self.headers,
                                     json={**payload, "expected_revision": 999})
            allowed = self.client.post("/api/agent/task-discuss", headers=self.headers, json=payload)
        self.assertEqual(400, blocked.status_code)
        self.assertEqual(409, stale.status_code)
        self.assertEqual({"answer": "先讀課綱"}, allowed.json())
        self.assertEqual(2, generate.call_count)
        sent = json.loads(generate.call_args_list[0].args[0])
        self.assertEqual({"goal", "confirmed_priority", "actions", "review"}, set(sent["task"]))
        self.assertNotIn("私人標題", repr(generate.call_args_list))
        self.assertNotIn(task["id"], repr(generate.call_args_list))
        # The reviewer sees the reply alone, so nothing planted in the task can address it.
        self.assertEqual({"reply": "先讀課綱"}, json.loads(generate.call_args_list[1].args[0]))
        current = self.client.get(f"/api/study-tasks/{task['id']}", headers=self.headers).json()
        self.assertEqual(task["revision"], current["revision"])

    def test_same_origin_guard_and_extraneous_fields(self):
        endpoint = "/api/agent/plan-edit"
        self.assertEqual(403, self.client.post(endpoint, json={"question": "移動課"}).status_code)
        self.assertEqual(400, self.client.post(endpoint, headers=self.headers,
                         json={"question": "移動課", "private": "data"}).status_code)

    def test_bad_model_output_and_provider_failure_are_safe(self):
        with patch("nutn_agent.agent_collaboration._generate", return_value=json.dumps({
            "action": [], "course": "", "target": "",
        })):
            with self.assertRaises(GenerationError):
                plan_edit("把圖學移到115-2", gemini_enabled=True)
        with patch("nutn_agent.agent_collaboration._generate", side_effect=GenerationError("暫時無法回應")):
            response = self.client.post("/api/agent/plan-edit", headers=self.headers,
                                        json={"question": "把圖學移到115-2", "gemini_enabled": True})
        self.assertEqual(502, response.status_code)
        self.assertNotIn("圖學", response.text)


if __name__ == "__main__":
    unittest.main()
