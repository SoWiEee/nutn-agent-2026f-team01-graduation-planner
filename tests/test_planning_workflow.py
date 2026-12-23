import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from langsmith import tracing_context

import nutn_agent.planning_workflow as workflow
from nutn_agent.planning_workflow import planning_workflow
from nutn_agent.tool_use import ToolHost


class PlanningWorkflowTests(unittest.TestCase):
    def test_resume_keeps_expiry_and_accumulates_processing_time(self):
        with patch.object(workflow.SESSIONS, "clock", return_value=100):
            first = planning_workflow({"question": "規劃候選課程", "executor": "langgraph"})
        with patch.object(workflow.SESSIONS, "clock", return_value=200):
            second = planning_workflow({"session_id": first["session_id"], "supplements": {"entry_year": 112}})
        with patch.object(workflow.SESSIONS, "clock", return_value=100 + workflow.TTL_SECONDS):
            self.assertIsNone(workflow.SESSIONS.get(first["session_id"]))
        self.assertGreaterEqual(second["orchestration"]["elapsed_ms"], first["orchestration"]["elapsed_ms"])

    def test_failed_graph_run_releases_checkpoint(self):
        with patch.object(workflow, "_build_result", side_effect=RuntimeError("fixture failure")):
            with self.assertRaises(RuntimeError):
                planning_workflow({"question": "資料結構課綱", "executor": "langgraph"})
        self.assertEqual(0, len(workflow.SESSIONS))
        assert workflow._SAVER is not None
        self.assertFalse(list(workflow._SAVER.list(None)))

    def setUp(self):
        saved_preferences = patch.object(workflow, "get_saved_preferences", return_value=None)
        saved_preferences.start()
        self.addCleanup(saved_preferences.stop)
        records = patch.object(workflow, "student_records_payload", return_value={"requirement_checklist": []})
        records.start()
        self.addCleanup(records.stop)
        with patch.object(workflow.SESSIONS, "clock", return_value=float("inf")):
            self.assertEqual(0, len(workflow.SESSIONS))

    def test_three_intents_and_equivalent_results(self):
        for question, intent in (
            ("112學年度入學畢業規則", "rules"),
            ("資料結構課綱", "course"),
            ("112學年度入學修課規劃", "plan"),
        ):
            with self.subTest(intent=intent):
                responses = []
                for executor in ("manual", "langgraph"):
                    response = planning_workflow({"question": question, "executor": executor})
                    if response["status"] == "needs_input":
                        initial = response["orchestration"]
                        response = planning_workflow({"session_id": response["session_id"], "supplements": {"completed_course_ids": [], "max_credits": 6}})
                        self.assertEqual(initial["run_id"], response["orchestration"]["run_id"])
                        self.assertEqual(initial["nodes"], response["orchestration"]["nodes"][:len(initial["nodes"])])
                    self.assertEqual("completed", response["status"])
                    self.assertEqual(intent, response["intent"])
                    self.assertEqual(0, response["orchestration"]["model_requests"])
                    self.assertIsNone(response["session_id"])
                    responses.append(response)
                self.assertEqual(responses[0]["result"], responses[1]["result"])
                if intent == "plan":
                    plan = responses[0]["result"]
                    self.assertEqual(6, plan["total_credits"])
                    self.assertEqual(["data-structures", "operating-systems"], [course["course_id"] for course in plan["courses"]])
                    self.assertEqual("partial_verified", plan["rule_status"])
                    self.assertTrue(all(course["source"]["url"].startswith("https://") for course in plan["courses"]))

    def test_pause_partial_resume_and_actual_graph_checkpoint(self):
        first = planning_workflow({"question": "請安排課程", "executor": "langgraph"})
        session_id = first["session_id"]
        self.assertEqual("needs_input", first["status"])
        self.assertEqual(["entry_year", "completed_course_ids", "max_credits"], [q["field"] for q in first["questions"]])
        self.assertEqual(1, first["orchestration"]["pause_count"])
        self.assertEqual("paused", first["orchestration"]["nodes"][-1]["status"])
        self.assertIn("本次不排除任何課程", first["questions"][1]["label"])
        self.assertEqual(["plan", "collect_inputs"], [node["name"] for node in first["orchestration"]["nodes"]])
        snapshot = workflow._graph_instance([]).get_state({"configurable": {"thread_id": session_id}})
        self.assertEqual("collect_inputs", snapshot.next[0])
        self.assertTrue(snapshot.tasks[0].interrupts)
        second = planning_workflow({"session_id": session_id, "supplements": {"entry_year": 112}})
        self.assertEqual(["completed_course_ids", "max_credits"], [q["field"] for q in second["questions"]])
        self.assertEqual((2, 1), (second["orchestration"]["pause_count"], second["orchestration"]["resume_count"]))
        self.assertEqual(first["orchestration"]["run_id"], second["orchestration"]["run_id"])
        self.assertEqual(["plan", "collect_inputs", "collect_inputs"], [node["name"] for node in second["orchestration"]["nodes"]])
        final = planning_workflow({"session_id": session_id, "supplements": {"completed_course_ids": [], "max_credits": 3}})
        self.assertEqual("completed", final["status"])
        self.assertEqual(3, final["result"]["total_credits"])
        self.assertEqual((2, 2), (final["orchestration"]["pause_count"], final["orchestration"]["resume_count"]))
        self.assertEqual(first["orchestration"]["run_id"], final["orchestration"]["run_id"])
        self.assertEqual(["plan", "collect_inputs", "collect_inputs", "collect_inputs", "execute", "verify"], [node["name"] for node in final["orchestration"]["nodes"]])
        self.assertEqual(2, len(first["orchestration"]["nodes"]))
        self.assertIsNone(workflow.SESSIONS.get(session_id))
        assert workflow._SAVER is not None
        self.assertNotIn(session_id, workflow._SAVER.storage)

    def test_explicit_empty_and_all_completed(self):
        first = planning_workflow({"question": "112學年度入學規劃"})
        response = planning_workflow({"session_id": first["session_id"], "supplements": {"completed_course_ids": list(workflow.COURSE_IDS), "max_credits": 24}})
        self.assertEqual("completed", response["status"])
        self.assertEqual([], response["result"]["courses"])
        self.assertEqual(0, response["result"]["total_credits"])
        self.assertTrue(any("本次排除" in warning for warning in response["result"]["warnings"]))

    def test_verification_blocks_inconsistent_candidate_credits(self):
        for executor in ("manual", "langgraph"):
            with self.subTest(executor=executor):
                original = workflow._build_result

                def inconsistent(state):
                    update = original(state)
                    assert update["result"] is not None
                    update["result"]["total_credits"] += 1
                    return update

                with patch.object(workflow, "_build_result", side_effect=inconsistent):
                    response = planning_workflow({"question": "112入學規劃", "executor": executor})
                    if response["status"] == "needs_input":
                        response = planning_workflow({"session_id": response["session_id"], "supplements": {
                            "completed_course_ids": [], "max_credits": 3,
                        }})
                self.assertEqual("verification_failed", response["status"])
                self.assertIsNone(response["result"])
                self.assertEqual("verify", response["orchestration"]["nodes"][-1]["name"])

    def test_validation_precedes_mutation_and_rejects_restart_fields(self):
        first = planning_workflow({"question": "規劃"})
        session_id = first["session_id"]
        original = json.dumps(workflow.SESSIONS.get(session_id), ensure_ascii=False, sort_keys=True)
        bad = (
            {"session_id": session_id, "supplements": {"entry_year": True}},
            {"session_id": session_id, "supplements": {"completed_course_ids": ["data-mining", "data-mining"]}},
            {"session_id": session_id, "supplements": {"completed_course_ids": ["unknown"]}},
            {"session_id": session_id, "supplements": {"max_credits": 2}},
            {"session_id": session_id, "supplements": {"mystery": 1}},
            {"session_id": session_id, "supplements": {}, "question": "change"},
        )
        for payload in bad:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                planning_workflow(payload)
            self.assertEqual(original, json.dumps(workflow.SESSIONS.get(session_id), ensure_ascii=False, sort_keys=True))
        with self.assertRaises(ValueError):
            planning_workflow({"question": "x", "executor": "other"})
        self.assertEqual(1, len(workflow.SESSIONS))

    def test_unsupported_year_and_source_failure(self):
        self.assertEqual("unsupported", planning_workflow({"question": "你好"})["status"])
        self.assertEqual("completed", planning_workflow({"question": "112入學的畢業規則"})["status"])
        self.assertEqual("unsupported", planning_workflow({"question": "113學年度入學的畢業規則"})["status"])
        self.assertEqual("needs_input", planning_workflow({"question": "我還差132學分才能畢業嗎"})["status"])
        self.assertEqual("needs_input", planning_workflow({"question": "112 畢業規則"})["status"])
        first = planning_workflow({"question": "畢業規則"})
        self.assertEqual("needs_input", first["status"])
        response = planning_workflow({"session_id": first["session_id"], "supplements": {"entry_year": 113}})
        self.assertEqual("unsupported", response["status"])
        with patch.object(workflow, "load_tool_host", side_effect=OSError("unavailable")):
            response = planning_workflow({"question": "資料結構課綱"})
            if response["status"] == "needs_input":
                response = planning_workflow({"session_id": response["session_id"], "supplements": {"course_id": "data-structures"}})
            self.assertEqual("source_unavailable", response["status"])

    def test_ttl_capacity_resume_limit_and_no_writes(self):
        with patch.object(workflow.SESSIONS, "clock", return_value=100):
            first = planning_workflow({"question": "規劃"})
        with patch.object(workflow.SESSIONS, "clock", return_value=100 + workflow.TTL_SECONDS):
            with self.assertRaisesRegex(ValueError, "已過期或不存在"):
                planning_workflow({"session_id": first["session_id"], "supplements": {}})
        with patch.object(workflow.SESSIONS, "cap", 1):
            first = planning_workflow({"question": "規劃"})
            with self.assertRaisesRegex(ValueError, "已滿"):
                planning_workflow({"question": "規劃"})
        with patch.object(workflow, "MAX_RESUMES", 1):
            response = planning_workflow({"session_id": first["session_id"], "supplements": {"entry_year": 112}})
        self.assertEqual("unsupported", response["status"])
        self.assertIsNone(response["session_id"])
        self.assertEqual(1, response["orchestration"]["resume_count"])
        with self.assertRaisesRegex(ValueError, "已過期或不存在"):
            planning_workflow({"session_id": first["session_id"], "supplements": {}})
        with patch.object(workflow, "load_tool_host", wraps=workflow.load_tool_host) as host_factory:
            planning_workflow({"question": "112學年度入學畢業規則"})
            host_factory.assert_not_called()

    def test_concurrent_sessions_do_not_cross_inputs(self):
        def run(completed):
            first = planning_workflow({"question": "112學年度入學規劃", "executor": "langgraph"})
            return planning_workflow({"session_id": first["session_id"], "supplements": {"completed_course_ids": completed, "max_credits": 3}})["result"]["courses"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(run, ([], ["data-structures"])))
        self.assertEqual("data-structures", a[0]["course_id"])
        self.assertEqual("operating-systems", b[0]["course_id"])

    def test_plan_is_read_only_and_trace_omits_inputs(self):
        with patch.object(ToolHost, "_save_plan_draft", side_effect=AssertionError("unexpected write")):
            first = planning_workflow({"question": "112學年度入學規劃我私人的課程"})
            final = planning_workflow({"session_id": first["session_id"], "supplements": {"completed_course_ids": ["data-mining"], "max_credits": 3}})
        self.assertEqual("completed", final["status"])
        trace = json.dumps(final["orchestration"], ensure_ascii=False)
        self.assertNotIn("我私人的課程", trace)
        self.assertNotIn("data-mining", trace)

    def test_private_record_projection_withholds_passed_and_uncertain_courses(self):
        records = {"requirement_checklist": [
            {"title": "資料結構", "credits": 3, "status": "reported_passed"},
            {"title": "作業系統", "credits": 3, "status": "in_progress"},
        ]}
        with patch.object(workflow, "student_records_payload", return_value=records):
            first = planning_workflow({"question": "112學年度入學規劃"})
            final = planning_workflow({"session_id": first["session_id"], "supplements": {
                "completed_course_ids": [], "max_credits": 24}})
        self.assertEqual("completed", final["status"])
        self.assertNotIn("data-structures", [course["course_id"] for course in final["result"]["courses"]])
        self.assertNotIn("operating-systems", [course["course_id"] for course in final["result"]["courses"]])
        self.assertEqual("in_progress", final["result"]["pending_confirmation"][0]["status"])
        self.assertNotIn("requirement_checklist", json.dumps(final["orchestration"]))

    def test_imported_records_skip_repeated_completed_course_question_in_both_executors(self):
        records = {"status": "imported", "requirement_checklist": [
            {"title": "資料結構", "credits": 3, "status": "reported_passed"},
            {"title": "作業系統", "credits": 3, "status": "awaiting_confirmation"},
        ]}
        with patch.object(workflow, "student_records_payload", return_value=records):
            for executor in ("manual", "langgraph"):
                with self.subTest(executor=executor):
                    first = planning_workflow({"question": "規劃", "executor": executor})
                    self.assertEqual("needs_input", first["status"])
                    self.assertEqual(["entry_year", "max_credits"], [item["field"] for item in first["questions"]])
                    final = planning_workflow({"session_id": first["session_id"], "supplements": {
                        "entry_year": 112, "max_credits": 24}})
                    self.assertEqual("completed", final["status"])
                    selected = [course["course_id"] for course in final["result"]["courses"]]
                    self.assertNotIn("data-structures", selected)
                    self.assertNotIn("operating-systems", selected)
                    self.assertEqual("awaiting_confirmation", final["result"]["pending_confirmation"][0]["status"])
                    self.assertNotIn("requirement_checklist", json.dumps(final["orchestration"]))

    def test_langgraph_disables_provider_tracing_for_student_input(self):
        with patch("langsmith.tracing_context", wraps=tracing_context) as context:
            response = planning_workflow({"question": "資料結構課綱", "executor": "langgraph"})
        self.assertEqual("completed", response["status"])
        context.assert_called_once_with(enabled=False)

    def test_irrelevant_resume_does_not_consume_budget(self):
        for executor in ("manual", "langgraph"):
            with self.subTest(executor=executor):
                first = planning_workflow({"question": "請看課綱", "executor": executor})
                session_id = first["session_id"]
                for supplements in ({"max_credits": 3}, {}, {"course_id": "data-structures", "max_credits": 3}):
                    with self.assertRaisesRegex(ValueError, "目前詢問的欄位"):
                        planning_workflow({"session_id": session_id, "supplements": supplements})
                    session = workflow.SESSIONS.get(session_id)
                    assert session is not None
                    self.assertEqual((0, {}), (session["resume_count"], session["inputs"]))
                final = planning_workflow({"session_id": session_id, "supplements": {"course_id": "data-structures"}})
                self.assertEqual("completed", final["status"])
                self.assertEqual(1, final["orchestration"]["resume_count"])

    def test_resume_copies_mutable_course_list(self):
        first = planning_workflow({"question": "112入學規劃"})
        excluded = ["data-structures"]
        second = planning_workflow({"session_id": first["session_id"], "supplements": {"completed_course_ids": excluded}})
        self.assertEqual("needs_input", second["status"])
        excluded.clear()
        final = planning_workflow({"session_id": first["session_id"], "supplements": {"max_credits": 3}})
        self.assertEqual("operating-systems", final["result"]["courses"][0]["course_id"])


if __name__ == "__main__":
    unittest.main()
