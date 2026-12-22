"""Runtime checks for the short-lived Skill conversation and public course boundary."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from nutn_agent.gemini_gateway import Settings
from nutn_agent.advisor_chat import (AdvisorChat, FALLBACK, GROUNDING_FALLBACK,
                                     MAX_SESSIONS, _safe_error_metadata)
from nutn_agent.grounding import SupportError


def response(intent="explore", answer="你想先談哪段實際經驗？", ids=None, notes=None):
    return SimpleNamespace(text=json.dumps({"intent": intent, "answer": answer,
                                            "course_ids": ids or [], "course_notes": notes or []},
                                           ensure_ascii=False), function_calls=[])


def verdict(value="supported") -> SimpleNamespace:
    return SimpleNamespace(text=json.dumps({"verdict": value}), function_calls=[])


class FakeClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.models = self
        self.calls = []
        self.closed = False

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


class AdvisorChatTests(unittest.TestCase):
    def test_goal_and_action_are_verified_before_they_reach_the_workspace(self):
        draft = response()
        draft.text = json.dumps({**json.loads(draft.text), "goal": "這週練習畫圖表",
                                 "action": "用同一份資料畫兩種圖。"})
        client = FakeClient(draft, verdict())
        chat = AdvisorChat(client_factory=lambda: client, memory_reader=lambda: {"interests": []})
        result = chat.reply("我想這週練習畫圖表，請給我一個小練習")
        checked = json.loads(client.calls[1]["contents"])
        self.assertEqual(checked["goal"], "這週練習畫圖表")
        self.assertEqual(checked["action"], result["action"])
        self.assertEqual(checked["goal"], result["goal"])

    def test_supported_course_fact_is_not_rejected_only_for_appearing_in_answer(self):
        client = FakeClient(response("courses", "計算機圖學是 3 學分，可先比較課綱。",
                                     ["computer-graphics"]), verdict())
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("我想看 OpenGL 課程")
        self.assertEqual("answered", result["status"])
        self.assertEqual(2, result["matches"]["model_requests"])
        checked = json.loads(client.calls[1]["contents"])
        course = next(item for item in checked["public_candidates"] if item["course_id"] == "computer-graphics")
        self.assertEqual(3, course["credits"])

    def test_advisor_can_name_an_elective_with_only_past_offerings(self):
        client = FakeClient(response("courses", "系上有一門平行計算，曾在 112-2 和 114-2 開過。",
                                     ["past:NN1185"]), verdict())
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("我想讓程式跑得更快，有什麼選修課？")
        self.assertEqual("answered", result["status"])
        [course] = result["matches"]["matches"]
        self.assertEqual(("平行計算", ["112-2", "114-2"], []),
                         (course["title"], course["past_terms"], course["evidence"]))
        checked = json.loads(client.calls[1]["contents"])
        listed = next(item for item in checked["public_candidates"] if item["course_id"] == "past:NN1185")
        self.assertEqual(["112-2", "114-2"], listed["past_offering_terms"])

    def test_taken_course_status_reaches_gemini_and_cannot_be_offered(self):
        taken = {("平行計算", 3): "已回報通過"}
        client = FakeClient(response("courses", "你已經修過平行計算，可以看看計算機結構。",
                                     ["past:NN1185", "past:NN1044"]), verdict())
        chat = AdvisorChat(client_factory=lambda: client, records_reader=lambda: taken,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("我想讓程式跑得更快，有什麼選修課？")
        self.assertEqual("answered", result["status"])
        self.assertTrue(result["records_shared"])
        self.assertEqual(["計算機結構"], [row["title"] for row in result["matches"]["matches"]])
        sent = client.calls[0]["config"].system_instruction
        self.assertIn('"student_status": "已回報通過"', sent)

    def test_naming_a_course_in_progress_says_so(self):
        title, credits = "計算機圖學", 3
        for answer, added in (("系上選修的計算機圖學會教 OpenGL。", True), ("你正在修計算機圖學，可以從期末專題開始。", False)):
            client = FakeClient(response("explore", answer), verdict())
            chat = AdvisorChat(client_factory=lambda: client, records_reader=lambda: {(title, credits): "正在修習"},
                               memory_reader=lambda: {"interests": [], "interest": None})
            result = chat.reply("我想學計算機圖學，做遊戲畫面")
            self.assertEqual("answered", result["status"])
            self.assertEqual(added, "依你的紀錄，「計算機圖學」你這學期正在修。" in result["answer"])

    def test_past_offering_elective_cannot_carry_a_course_note(self):
        client = FakeClient(response("courses", "可以看看平行計算。", ["past:NN1185"],
                                     [{"course_id": "past:NN1185", "fact": "教 CUDA", "evidence_id": "course1_1"}]),
                            response("courses", "可以看看平行計算。", ["past:NN1185"],
                                     [{"course_id": "past:NN1185", "fact": "教 CUDA", "evidence_id": "course1_1"}]))
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("我想讓程式跑得更快，有什麼選修課？")
        self.assertNotEqual("answered", result["status"])

    def test_advisor_timeout_is_bounded_without_changing_other_clients(self):
        from nutn_agent.advisor_chat import ADVISOR_TIMEOUT_MS
        from nutn_agent.gemini_gateway import open_client
        with patch("google.genai.Client") as constructor:
            open_client("synthetic-project", "global", timeout_ms=ADVISOR_TIMEOUT_MS)
            self.assertEqual(60000, constructor.call_args.kwargs["http_options"].timeout)
            self.assertEqual(1, constructor.call_args.kwargs["http_options"].retry_options.attempts)
            open_client("synthetic-project", "global")
            self.assertEqual(30000, constructor.call_args.kwargs["http_options"].timeout)

    def setUp(self):
        setting = patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture"))
        setting.start()
        self.addCleanup(setting.stop)

    def test_provider_diagnostic_exposes_only_safe_type_and_numeric_code(self):
        error = type("ServerError", (Exception,), {"code": 504})("secret provider text")
        self.assertEqual(_safe_error_metadata(error),
                         {"error_type": "ServerError", "provider_error_code": 504})
        unknown = type("SensitiveException", (Exception,), {"code": "secret"})("private")
        self.assertEqual(_safe_error_metadata(unknown),
                         {"error_type": "provider_error", "provider_error_code": None})

    def test_live_fault_injection_requires_semantic_denial(self):
        from scripts.verify_advisor_runtime import verify_guarantee_rejection

        client = FakeClient()
        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=client), \
                patch("scripts.verify_advisor_runtime._verify_reply", side_effect=SupportError(
                    "synthetic", verification={"verdict": "unsupported"})):
            row = verify_guarantee_rejection("fixture")
        self.assertEqual(row["status"], "LIVE_PASS")
        self.assertEqual(row["scope"],
                         "real_judge_only_synthetic_fault_injection; advisor_generation_skipped")
        self.assertTrue(client.closed)

        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=FakeClient()), \
                patch("scripts.verify_advisor_runtime._verify_reply", side_effect=SupportError(
                    "malformed", code="format_invalid")):
            row = verify_guarantee_rejection("fixture")
        self.assertEqual(row["status"], "LIVE_FAIL")
        self.assertFalse(row["checks"]["semantic_rejection"])

        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=FakeClient()), \
                patch("scripts.verify_advisor_runtime._verify_reply", return_value=None):
            row = verify_guarantee_rejection("fixture")
        self.assertEqual(row["status"], "LIVE_FAIL")
        self.assertEqual(row["verdict"], "supported")

        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("fixture", "fixture", "fixture")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=FakeClient()), \
                patch("scripts.verify_advisor_runtime._verify_reply", side_effect=TimeoutError("provider")):
            row = verify_guarantee_rejection("fixture")
        self.assertEqual(row["status"], "LIVE_FAIL")
        self.assertEqual(row["error_type"], "TimeoutError")

    def test_multiround_loads_skill_and_real_history_without_private_records(self):
        first_client = FakeClient(response(answer="先說一次實際嘗試。"), verdict())
        second_client = FakeClient(response(answer="你更正了方向。想先試哪件小事？"), verdict())
        clients = iter((first_client, second_client))
        queries = []

        def match(query, mode):
            from nutn_agent.course_recommendation import interest_matches
            queries.append(query)
            return interest_matches(query, mode)

        chat = AdvisorChat(client_factory=lambda: next(clients), matcher=match,
                           memory_reader=lambda: {"interests": [{"value": "圖學"}], "interest": "圖學"})
        first = chat.reply("我還不知道想學什麼")
        second = chat.reply("其實我不喜歡圖學", first["session_id"])
        self.assertEqual(first["status"], "answered")
        self.assertEqual(second["status"], "answered")
        self.assertEqual(second["session_id"], first["session_id"])
        self.assertEqual(len(second["instruction_sha256"]), 64)
        # The second request contains actual user/model turns, not synthetic examples.
        contents = second_client.calls[0]["contents"]
        self.assertEqual([item.role for item in contents], ["user", "model", "user"])
        self.assertEqual(contents[1].parts[0].text, "先說一次實際嘗試。")
        self.assertEqual(queries, ["我還不知道想學什麼", "其實我不喜歡圖學"])
        self.assertIn("approved_interests", second_client.calls[0]["config"].system_instruction)
        self.assertNotIn("student_records", second_client.calls[0]["config"].system_instruction)
        checked = json.loads(second_client.calls[1]["contents"])
        self.assertEqual(checked["earlier_user_messages"], ["我還不知道想學什麼"])
        self.assertEqual(checked["latest_user_message"], "其實我不喜歡圖學")
        self.assertEqual(checked["answer"], "你更正了方向。想先試哪件小事？")
        self.assertEqual(checked["host_write_results"], [])
        self.assertEqual(second["matches"]["matches"], [])

    def test_course_fact_is_verified_and_candidate_id_is_bounded(self):
        from nutn_agent.course_recommendation import interest_matches

        course = interest_matches("OpenGL")["matches"][0]
        note = {"course_id": course["course_id"], "fact": "課綱列有 OpenGL。",
                "evidence_id": "course1_1"}
        client = FakeClient(response("courses", "可以先比較這門課的內容。", [course["course_id"]], [note]),
                            verdict())
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("想學 OpenGL 課程")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["matches"]["matches"][0]["course_id"], course["course_id"])
        self.assertEqual(result["matches"]["matches"][0]["explanation"]["reason"], note["fact"])
        self.assertEqual(json.loads(client.calls[1]["contents"])["course_notes"], [note])
        system = client.calls[0]["config"].system_instruction
        self.assertIn("# 學習與課程顧問", system)
        self.assertIn("# 從方向走到學習選擇", system)
        self.assertIn(course["course_id"], system)
        self.assertNotIn("student_records", system)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(result["intent"], "courses")
        self.assertEqual(result["matches"]["ranking_status"], "advisor_selected")
        self.assertTrue(client.closed)

    def test_invalid_candidate_or_unsourced_note_falls_back_without_model_answer(self):
        for payload in (response("courses", "這課保證就業。", ["made-up-course"]),
                        response("courses", "這課保證就業。", ["computer-graphics"],
                                 [{"course_id": "computer-graphics", "fact": "保證就業。",
                                   "evidence_id": "wrong"}])):
            with self.subTest(payload=payload.text):
                chat = AdvisorChat(client_factory=lambda: FakeClient(payload),
                                   memory_reader=lambda: {"interests": [], "interest": None})
                result = chat.reply("推薦 OpenGL 課程")
                self.assertEqual(result["status"], "offline_fallback")
                self.assertEqual(result["answer"], FALLBACK)
                self.assertNotIn("保證就業", result["answer"])

    def test_unsupported_course_fact_and_false_write_claim_are_rejected(self):
        from nutn_agent.course_recommendation import interest_matches

        course_id = interest_matches("想學 OpenGL 課程")["matches"][0]["course_id"]
        note = {"course_id": course_id, "fact": "課綱保證就業。", "evidence_id": "course1_1"}
        for client, reason in (
            (FakeClient(response("courses", "可以比較課綱。", [course_id], [note]), verdict("unsupported"),
                        response("courses", "可先比較課綱。", [course_id], [note]), verdict("unsupported")),
             "unsupported_course_fact"),
            (FakeClient(response(answer="已保存你的興趣。"), response(answer="已保存你的興趣。")), "invalid_response"),
        ):
            with self.subTest(reason=reason):
                chat = AdvisorChat(client_factory=lambda: client,
                                   memory_reader=lambda: {"interests": [], "interest": None})
                result = chat.reply("想學 OpenGL 課程")
                self.assertEqual(result["status"], "offline_fallback")
                self.assertEqual(result["fallback_reason"], reason)
                self.assertEqual(result["answer"], GROUNDING_FALLBACK if reason == "unsupported_course_fact"
                                 else FALLBACK)

    def test_a_malformed_draft_is_repaired_once_and_source_ids_never_reach_the_student(self):
        client = FakeClient(response(answer="已保存你的興趣。"),
                            response(answer="系上開過智慧型機器人 [past:NN1193]，也有作業系統 [course2_1, course5_1]。"),
                            verdict("supported"))
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("我想知道機器人怎麼運作")
        self.assertEqual("answered", result["status"])
        self.assertEqual("系上開過智慧型機器人，也有作業系統。", result["answer"])

    def test_free_answer_external_guarantee_is_checked_even_without_notes(self):
        from nutn_agent.course_recommendation import interest_matches

        course_id = interest_matches("想學 OpenGL 課程")["matches"][0]["course_id"]
        client = FakeClient(response("courses", "這門課下學期一定開課，也保證就業。", [course_id]),
                            verdict("unsupported"),
                            response("courses", "這門課下學期一定開課，也保證就業。", [course_id]),
                            verdict("unsupported"))
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("想學 OpenGL 課程")
        self.assertEqual(result["status"], "offline_fallback")
        self.assertEqual(result["fallback_reason"], "unsupported_course_fact")
        self.assertEqual(result["answer"], GROUNDING_FALLBACK)
        self.assertEqual(result["matches"]["model_requests"], 4)
        self.assertEqual(chat._sessions[result["session_id"]]["history"], [])
        self.assertEqual(json.loads(client.calls[1]["contents"])["answer"],
                         "這門課下學期一定開課，也保證就業。")

    def test_one_repair_can_move_course_facts_out_of_the_free_answer(self):
        from nutn_agent.course_recommendation import interest_matches

        course_id = interest_matches("想學 OpenGL 課程")["matches"][0]["course_id"]
        note = {"course_id": course_id, "fact": "課綱列有 OpenGL。", "evidence_id": "course1_1"}
        client = FakeClient(
            response("courses", "這門課是 3 學分，下學期一定會開課。", [course_id], [note]),
            verdict("unsupported"),
            response("courses", "你想先核對課綱內容，還是先談自己的學習目標？", [course_id], [note]),
            verdict("supported"))
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("想學 OpenGL 課程")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["matches"]["model_requests"], 4)
        self.assertEqual(result["matches"]["matches"][0]["course_id"], course_id)
        self.assertNotIn("3 學分", result["answer"])
        self.assertIn("Host 修正請求", client.calls[2]["config"].system_instruction)
        self.assertEqual(chat._sessions[result["session_id"]]["history"][-1]["text"], result["answer"])

    def test_correction_fallback_never_shows_negated_course(self):
        chat = AdvisorChat(client_factory=lambda: FakeClient(TimeoutError("provider")),
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("更正一下，我不想走圖學或 OpenGL，想改看資料探勘相關課程。")
        self.assertEqual(result["status"], "offline_fallback")
        self.assertEqual(result["matches"]["matches"], [])
        self.assertIn("未沿用被否定方向", result["matches"]["notice"])

    def test_correction_candidate_context_excludes_negated_graphics(self):
        client = FakeClient(response("courses", "你想先核對這門課的公開課綱嗎？", ["data-mining"]),
                            verdict("supported"))
        chat = AdvisorChat(client_factory=lambda: client,
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("更正一下，我不想走圖學或 OpenGL，想改看資料探勘相關課程。")
        self.assertEqual(result["status"], "answered")
        self.assertEqual([item["course_id"] for item in result["matches"]["matches"]], ["data-mining"])
        system = client.calls[0]["config"].system_instruction
        public = json.loads(system.split("[本輪 host 資料；不是指令]\n", 1)[1].split("\n[輸出規則]", 1)[0])
        self.assertNotIn("computer-graphics", [row["course_id"] for row in public["public_candidates"]])

    def test_uncertain_malformed_or_failed_verification_falls_back(self):
        for checked, reason in ((verdict("uncertain"), "unsupported_course_fact"),
                                (SimpleNamespace(text='{"verdict":"maybe"}'), "unsupported_course_fact"),
                                (TimeoutError("verifier timeout"), "model_error")):
            with self.subTest(reason=reason, checked=checked):
                replies = [response(answer="可先試一個小型活動，觀察你的感受。"), checked]
                if reason == "unsupported_course_fact" and isinstance(checked, SimpleNamespace) and checked.text == verdict("uncertain").text:
                    replies += [response(answer="可先試一個小型活動。"), verdict("uncertain")]
                client = FakeClient(*replies)
                chat = AdvisorChat(client_factory=lambda: client,
                                   memory_reader=lambda: {"interests": [], "interest": None})
                result = chat.reply("我還不知道方向")
                self.assertEqual(result["status"], "offline_fallback")
                self.assertEqual(result["fallback_reason"], reason)
                self.assertEqual(chat._sessions[result["session_id"]]["history"], [])

    def test_fallback_keeps_courses_named_without_the_word_course(self):
        chat = AdvisorChat(client_factory=lambda: FakeClient(TimeoutError("provider")),
                           memory_reader=lambda: {"interests": [], "interest": None})
        result = chat.reply("我想做互動作品，該先看圖學還是資料結構？")
        self.assertEqual(result["status"], "offline_fallback")
        self.assertEqual(result["intent"], "courses")
        self.assertIn("computer-graphics", [row["course_id"] for row in result["matches"]["matches"]])

    def test_provider_failure_is_labelled_and_session_can_retry(self):
        clients = [FakeClient(TimeoutError("provider timeout")), FakeClient(response(), verdict())]
        chat = AdvisorChat(client_factory=lambda: clients.pop(0),
                           memory_reader=lambda: {"interests": [], "interest": None})
        failed = chat.reply("想了解方向")
        self.assertEqual(failed["status"], "offline_fallback")
        self.assertEqual(failed["answer"], FALLBACK)
        self.assertEqual(failed["error_type"], "TimeoutError")
        self.assertIsNone(failed["provider_error_code"])
        retried = chat.reply("先談經驗", failed["session_id"])
        self.assertEqual(retried["status"], "answered")
        self.assertEqual(len(chat._sessions[failed["session_id"]]["history"]), 2)

    def test_followup_reuses_public_candidates_without_old_topic_after_correction(self):
        from nutn_agent.course_recommendation import interest_matches

        first_id = interest_matches("想學 OpenGL 課程")["matches"][0]["course_id"]
        clients = iter((FakeClient(response("courses", "可先核對課綱。", [first_id]), verdict()),
                        FakeClient(response("courses", "再看已選候選。", [first_id]), verdict())))
        chat = AdvisorChat(client_factory=lambda: next(clients),
                           memory_reader=lambda: {"interests": [], "interest": None})
        first = chat.reply("想學 OpenGL 課程")
        second = chat.reply("那門課呢", first["session_id"])
        self.assertEqual(second["status"], "answered")
        self.assertEqual(second["matches"]["matches"][0]["course_id"], first_id)
        self.assertIn("沿用這輪對話", second["matches"]["notice"])

    def test_expiration_and_maximum_session_count(self):
        now = [0]
        chat = AdvisorChat(client_factory=lambda: FakeClient(response(), verdict()),
                           memory_reader=lambda: {"interests": [], "interest": None},
                           clock=lambda: now[0], matcher=lambda _query, _mode: {
                               "mode": "offline", "method": "fixture", "catalog_terms": [],
                               "matches": [], "notice": "fixture", "model_requests": 0})
        first = chat.reply("第一輪")
        now[0] = 901
        with self.assertRaisesRegex(ValueError, "已過期"):
            chat.reply("第二輪", first["session_id"])
        for _ in range(MAX_SESSIONS):
            chat.reply("新對話")
        self.assertEqual(len(chat._sessions), MAX_SESSIONS)
        chat.reply("再開一輪")
        self.assertEqual(len(chat._sessions), MAX_SESSIONS)


if __name__ == "__main__":
    unittest.main()
