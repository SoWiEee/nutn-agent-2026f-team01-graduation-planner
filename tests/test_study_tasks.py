"""Synthetic directed and exploratory task flow; never reads real student data."""

import tempfile
import unittest
from uuid import uuid4
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.semester_planner import build_semester_plan
from nutn_agent.study_tasks import MAX_TASKS, StudyTaskStore
from nutn_agent.web import app


class StudyTaskFlowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        storage = Path(directory.name) / "private" / "study_tasks.json"
        factory = lambda: StudyTaskStore(storage)
        override = patch("nutn_agent.web.StudyTaskStore", side_effect=factory)
        override.start()
        self.addCleanup(override.stop)
        self.client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        self.client.headers.update({"Sec-Fetch-Site": "same-origin"})
        self.addCleanup(self.client.close)
        self.storage = storage
        self.headers = {"Origin": "http://127.0.0.1:8765"}

    def _create(self, kind, title, goal, ids, priority):
        response = self.client.post("/api/study-tasks", headers=self.headers, json={
            "kind": kind, "title": title, "goal": goal, "selected_course_ids": ids,
            "proposed_priority": priority,
        })
        self.assertEqual(200, response.status_code, response.text)
        return response.json()

    def _step(self, task, operation, text=None):
        payload = {"expected_revision": task["revision"], "operation": operation}
        if text is not None:
            payload["text"] = text
        return self.client.post(f"/api/study-tasks/{task['id']}/transition", headers=self.headers, json=payload)

    def test_directed_student_confirms_selected_priority_then_actions_and_review(self):
        task = self._create("directed", "圖學方向", "先了解圖學並比較資料結構", ["computer-graphics"], "selected_first")
        self.assertIsNone(task["confirmed_priority"])
        self.assertEqual(409, self._step(task, "add_action", "核對圖學課綱").status_code)
        self.assertEqual([], StudyTaskStore(self.storage).get(task["id"])["actions"])

        confirmed = self._step(task, "confirm")
        self.assertEqual(200, confirmed.status_code, confirmed.text)
        task = confirmed.json()
        self.assertEqual("selected_first", task["confirmed_priority"])
        self.assertEqual(409, self._step({**task, "revision": 1}, "confirm").status_code)
        action = self._step(task, "add_action", "核對圖學課綱與未來開課")
        self.assertEqual(200, action.status_code, action.text)
        task = action.json()
        reviewed = self._step(task, "review", "已比較課綱；下次確認正式課表")
        self.assertEqual(200, reviewed.status_code, reviewed.text)
        task = reviewed.json()
        self.assertEqual(4, task["revision"])
        self.assertEqual(task, StudyTaskStore(self.storage).get(task["id"]))
        self.assertEqual(task, self.client.get(f"/api/study-tasks/{task['id']}").json())
        self.assertEqual(409, self._step(task, "add_action", "錯誤加寫").status_code)

    def test_exploratory_student_can_save_non_course_action_and_resume_after_restart(self):
        task = self._create("exploratory", "探索方向", "我還不確定想學什麼，先整理課綱興趣", [], "required_first")
        self.assertEqual([], task["selected_course_ids"])
        self.assertEqual(409, self._step(task, "review", "尚未行動").status_code)
        task = self._step(task, "confirm").json()
        task = self._step(task, "add_action", "比較兩門公開課綱的主題").json()
        self.assertEqual([task["id"]], [item["id"] for item in StudyTaskStore(self.storage).list()])
        task = self._step(task, "review", "更想先看專題形式，暫不選課").json()
        self.assertEqual("required_first", task["confirmed_priority"])
        self.assertEqual("更想先看專題形式，暫不選課", StudyTaskStore(self.storage).get(task["id"])["review"])

    def test_delete_frees_capacity_and_requires_current_revision(self):
        store = StudyTaskStore(self.storage)
        payload = {"kind": "exploratory", "title": "探索", "goal": "先看課綱",
                   "selected_course_ids": [], "proposed_priority": "required_first"}
        tasks = [store.create(payload) for _ in range(MAX_TASKS)]
        task = self._step(tasks[0], "confirm").json()
        url = f"/api/study-tasks/{task['id']}"
        with self.assertRaisesRegex(ValueError, "儲存空間已滿"):
            store.create(payload)
        self.assertEqual(409, self.client.request(
            "DELETE", url, headers=self.headers, json={"expected_revision": 1}
        ).status_code)
        self.assertEqual(403, self.client.request(
            "DELETE", url, headers={**self.headers, "Sec-Fetch-Site": "cross-site"},
            json={"expected_revision": task["revision"]}
        ).status_code)
        self.assertEqual(204, self.client.request(
            "DELETE", url, headers=self.headers, json={"expected_revision": task["revision"]}
        ).status_code)
        self.assertEqual(404, self.client.get(url).status_code)
        replacement = store.create(payload)
        self.assertEqual([item["id"] for item in tasks[1:]] + [replacement["id"]],
                         [item["id"] for item in store.list()])

    def test_private_boundary_validation_and_no_store(self):
        task = self._create("directed", "課程方向", "了解圖學", [], "required_first")
        response = self.client.get("/api/study-tasks")
        self.assertEqual("no-store", response.headers["cache-control"])
        self.assertEqual(403, self.client.get("/api/study-tasks", headers={"Sec-Fetch-Site": "cross-site"}).status_code)
        self.assertEqual(400, self.client.post("/api/study-tasks", headers=self.headers, json={
            "kind": "directed", "title": "無效", "goal": "測試", "selected_course_ids": ["made-up"],
            "proposed_priority": "selected_first",
        }).status_code)
        self.assertEqual(1, StudyTaskStore(self.storage).get(task["id"])["revision"])

    def test_malformed_priority_types_return_400_and_do_not_mutate(self):
        for invalid in (None, [], {}, 1, True):
            with self.subTest(invalid=invalid):
                response = self.client.post("/api/study-tasks", headers=self.headers, json={
                    "kind": "directed", "title": "合成任務", "goal": "比較公開課程",
                    "selected_course_ids": [], "proposed_priority": invalid,
                })
                self.assertEqual(400, response.status_code, response.text)
                self.assertEqual([], StudyTaskStore(self.storage).list())

    def test_planner_http_rejects_malformed_priority_without_private_records(self):
        with patch("nutn_agent.web.student_records_payload", return_value={}) as records:
            for invalid in (None, [], {}, 1, True):
                with self.subTest(invalid=invalid):
                    response = self.client.post("/api/semester-plan", headers=self.headers,
                                                json={"priority_policy": invalid})
                    self.assertEqual(400, response.status_code, response.text)
            self.assertEqual(5, records.call_count)

    def test_confirmed_priority_changes_conditional_order_but_not_eligibility(self):
        records = {"status": "imported", "source": "synthetic", "progress": {"professional_elective": {"completed_credits": 10}},
                   "requirement_checklist": [{"code": "NN1001", "title": "微積分(一)", "credits": 3,
                                              "category": "professional_required", "status": "no_matching_record"}],
                   "unresolved_requirements": []}
        history = {"source": {"title": "Synthetic history", "url": "https://example.test/history"},
                   "covered_terms": ["115-1"], "offerings": [
                       {"term": "115-1", "course_code": "159001", "title": "微積分(一)", "credits": 3, "detail_url": "https://example.test/required"},
                       {"term": "115-1", "course_code": "159024", "title": "計算機圖學", "credits": 3, "detail_url": "https://example.test/graphics"},
                   ]}
        options: dict = {"history": history, "start_term": "116-1", "term_count": 1, "max_credits": 3,
                   "selected_course_ids": ["computer-graphics"]}
        required = build_semester_plan(records, **options)
        selected = build_semester_plan(records, **options, priority_policy="selected_first")
        self.assertEqual("微積分(一)", required["terms"][0]["courses"][0]["title"])
        self.assertEqual("計算機圖學", selected["terms"][0]["courses"][0]["title"])
        self.assertEqual("微積分(一)", selected["unscheduled"][0]["title"])
        self.assertIn("學分上限", selected["unscheduled"][0]["reason"])
        self.assertNotEqual(required["basis_version"], selected["basis_version"])

    def test_not_found_and_conflict_details(self):
        url = "/api/study-tasks/" + str(uuid4())
        self.assertEqual((404, {"error": "找不到學習任務。"}), (lambda r: (r.status_code, r.json()))(self.client.get(url)))
        r = self.client.post(url + "/transition", headers=self.headers, json={"operation": "confirm", "expected_revision": 1})
        self.assertEqual((404, {"error": "找不到學習任務。"}), (r.status_code, r.json()))
        r = self.client.request("DELETE", url, headers=self.headers, json={"expected_revision": 1})
        self.assertEqual((404, {"error": "找不到學習任務。"}), (r.status_code, r.json()))
        task = StudyTaskStore(self.storage).create({"kind": "exploratory", "title": "探索", "goal": "先看課綱",
                                                    "selected_course_ids": [], "proposed_priority": "required_first"})
        r = self.client.request("DELETE", f"/api/study-tasks/{task['id']}", headers=self.headers, json={"expected_revision": 9})
        self.assertEqual((409, {"error": "任務版本已更新，請重新載入後確認。"}), (r.status_code, r.json()))


if __name__ == "__main__":
    unittest.main()
