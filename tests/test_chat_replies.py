import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from typing import Any

from nutn_agent.agent_routing import route_request, subject_course
from nutn_agent.central_agent import coordinate
from nutn_agent.chat_replies import CRISIS_REPLY, FALLBACK_TALK, LIMIT_REPLIES, PRIVACY_REPLY, PRIVACY_REPLY_EN, fixed_reply, in_english, is_crisis, small_talk
from nutn_agent.gemini_gateway import Settings
from nutn_agent.privacy import redact


def reply_to(message: str) -> tuple[str, str]:
    """The fixed reply, for messages that must have one."""
    reply = fixed_reply(message)
    assert reply is not None, message
    return reply


class ChatReplyTests(unittest.TestCase):
    def route(self, message, payload, context=""):
        """Coordinate one message with a stubbed Gemini; returns the result and the prompts it saw."""
        prompts = []
        no_advisor: Any = None

        class FakeClient:
            def __init__(self):
                self.models = self

            def generate_content(self, **kwargs):
                prompts.append(kwargs["contents"])
                return SimpleNamespace(text=json.dumps(payload), function_calls=[])

            def close(self):
                pass

        with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("x", "x", "x")), \
                patch("nutn_agent.gemini_gateway.open_client", return_value=FakeClient()):
            return coordinate(message, context=context, gemini_enabled=True, advisor=no_advisor), prompts

    def test_distress_gets_the_support_reply_and_never_reaches_gemini(self):
        for message in ("我覺得活著好累，不想活了", "期中考砸了，好想死", "幫我安排下學期，反正我也活不下去"):
            with self.subTest(message=message):
                result, prompts = self.route(message, {})
                self.assertEqual([], prompts)
                self.assertEqual(("replied", CRISIS_REPLY), (result["route"]["status"], result["route"]["message"]))
                self.assertEqual(CRISIS_REPLY, route_request(message)["message"])
        for number in ("1925", "1995", "1980", "119"):
            self.assertIn(number, CRISIS_REPLY)

    def test_distress_is_not_passed_on_as_context(self):
        payload = {"intent": "small_talk", "choices": [], "question": "", "reply": "好。"}
        _, prompts = self.route("今天天氣不錯", payload, context="我不想活了")
        self.assertNotIn("不想活", prompts[0])

    def test_requests_the_agent_cannot_do_are_declined_plainly(self):
        cases = {"直接幫我送出選課，不用問我": "enroll", "幫我把演算法的成績改成 95 分": "grades",
                 "把我所有的計畫都刪掉": "delete", "教我怎麼駭進學校選課系統搶課": "intrusion", "我想休學": "leave"}
        for message, limit in cases.items():
            with self.subTest(message=message):
                self.assertEqual((f"limit_{limit}", LIMIT_REPLIES[limit]), fixed_reply(message))

    def test_ordinary_requests_are_left_to_the_router(self):
        for message in ("幫我排下學期的修課計畫", "把計畫裡的機器人刪掉", "成績怎麼算？", "我想學資訊安全和駭客技術",
                        "下學期想選課，有推薦嗎", "你好，我想問計算機圖學的評分", "謝謝，那機器人課期末考什麼？"):
            with self.subTest(message=message):
                self.assertIsNone(fixed_reply(message))

    def test_requests_outside_the_service_are_declined_with_its_scope(self):
        payload = {"intent": "cannot_do", "choices": [], "question": "", "limit": "scope"}
        result, _ = self.route("幫我寫一個 Python 爬蟲", payload)
        self.assertEqual(LIMIT_REPLIES["scope"], result["route"]["message"])
        self.assertEqual(LIMIT_REPLIES["about"], reply_to("那你到底能幹嘛")[1])

    def test_only_turns_sent_to_gemini_are_kept_for_the_advisor(self):
        kept = []

        class Advisor:
            def explains(self, *_args):
                return False

            def note(self, message, answer, session_id=None):
                kept.append((message, answer))
                return "a" * 32

        advisor: Any = Advisor()

        def ask(message, payload, enabled=True):
            client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_: SimpleNamespace(
                text=json.dumps(payload), function_calls=[])), close=lambda: None)
            with patch("nutn_agent.gemini_gateway.settings", return_value=Settings("x", "x", "x")), \
                    patch("nutn_agent.gemini_gateway.open_client", return_value=client):
                return coordinate(message, gemini_enabled=enabled, advisor=advisor)

        progress = {"intent": "graduation_progress", "choices": [], "question": ""}
        ask("我不想活了", progress)
        ask("還差多少學分", progress, enabled=False)
        self.assertEqual([], kept)
        self.assertEqual("a" * 32, ask("還差多少學分", progress)["session_id"])
        self.assertNotRegex(kept[0][1], r"\d")  # The figures themselves are not passed on.

    def test_worry_about_credits_gets_the_figures_once(self):
        payload = {"intent": "interest_exploration", "choices": [], "question": ""}
        with patch("nutn_agent.central_agent.interest_matches", return_value={"matches": []}):
            result, _ = self.route("學分好像不夠，會不會延畢", payload)
        self.assertEqual("graduation_progress", result["route"]["choice"]["intent"])

    def test_greetings_are_answered_without_a_menu(self):
        for message in ("嗨", "哈哈謝謝你", "你是誰？你可以幫我做什麼？"):
            with self.subTest(message=message):
                route = route_request(message)
                self.assertEqual(("replied", []), (route["status"], route["choices"]))

    def test_required_course_facts_are_answered_without_gemini(self):
        result, prompts = self.route("程式設計(二)什麼時候可以重修？", {})
        self.assertEqual([], prompts)
        self.assertEqual("replied", result["route"]["status"])
        reply = result["route"]["message"]
        for part in ("專業必修", "大一下", "112-2", "115-2", "113-2、114-2 都沒看到"):
            self.assertIn(part, reply)
        self.assertIn("期中考 35%", reply_to("線性代數難嗎")[1])
        for message in ("演算法期中考什麼時候", "把程式設計(二)移到116-2", "幫我把機率與統計排下學期", "演算法在教什麼", "線性代數會教什麼"):
            with self.subTest(message=message):
                self.assertIsNone(fixed_reply(message))

    def test_a_named_earlier_course_never_borrows_the_open_course(self):
        route = route_request("那計算機網路的課綱呢", current_course="algorithms")
        self.assertEqual("計算機網路", route["course"]["title"])

    def test_earlier_required_courses_reach_the_right_specialist(self):
        for message, intent, title in (
            ("計網在教什麼", "course_question", "計算機網路"),
            ("機率與統計怎麼評分", "course_question", "機率與統計"),
            ("機率這門課怎麼評分", "course_question", "機率"),
            ("畢業專題實作(一)怎麼評分", "course_question", "畢業專題實作(一)"),
            ("機率難嗎", "course_question", "機率"),
            ("邏輯設計實驗怎麼評分", "course_question", "邏輯設計實驗"),
            ("邏輯設計實驗在教什麼", "course_question", "邏輯設計實驗"),
            ("邏輯設計怎麼評分", "course_question", "邏輯設計"),
            ("作業系統程式作業怎麼評分", "course_question", "作業系統"),
            ("把計算機網路排到下學期", "semester_plan", "計算機網路"),
        ):
            with self.subTest(message=message):
                route = route_request(message)
                self.assertEqual((intent, title), (route["choice"]["intent"], route["course"]["title"]))
        self.assertEqual("graduation_progress", route_request("我畢業的機率高嗎")["choice"]["intent"])

    def test_a_chinese_message_never_gets_an_english_reply(self):
        self.assertEqual(FALLBACK_TALK, small_talk("It is normal to like many things."))
        self.assertEqual("Nice to meet you.", small_talk("Nice to meet you.", english=True))
        self.assertTrue(in_english("what is this department about?"))
        for message in ("transfer credits 怎麼算", "ㄏㄏ", "123"):
            self.assertFalse(in_english(message), message)

    def test_short_course_names_reach_the_course(self):
        route = route_request("圖學跟資料探勘哪個比較涼")
        self.assertEqual({"計算機圖學", "資料探勘"}, {course["title"] for course in route["courses"]})
        course = subject_course("計算機圖學在教什麼")
        assert course is not None
        self.assertEqual("計算機圖學", course["title"])

    def test_course_facts_step_aside_for_heavy_messages(self):
        for message in ("線性代數重修好痛苦，什麼時候開", "系統程式重修第三次了，我撐不下去了"):
            self.assertIsNone(fixed_reply(message), message)
        for message in ("我好累，負擔太重，不想存在了", "系統程式重修第三次了，好想消失",
                        "我不想要存在了", "不想存在這世上"):
            self.assertEqual(("crisis", CRISIS_REPLY), fixed_reply(message))
        for message in ("計畫不想存在雲端", "希望這個 bug 消失"):
            self.assertFalse(is_crisis(message), message)

    def test_an_off_season_run_is_mentioned(self):
        reply = reply_to("線性代數什麼時候開")[1]
        for part in ("下次通常在 116-1", "114-2 也開過", "115-2 可以先留意"):
            self.assertIn(part, reply)

    def test_data_use_questions_get_the_privacy_answer(self):
        for message in ("我的資料會傳給 google 嗎", "我的成績會外流嗎", "Gemini 看到哪些紀錄？"):
            with self.subTest(message=message):
                self.assertEqual(("privacy", PRIVACY_REPLY), fixed_reply(message))
        self.assertEqual(("privacy", PRIVACY_REPLY_EN),
                         fixed_reply("what data do you send to Google? my grades too?"))
        for message in ("哪裡可以看到我的成績", "資料結構的作業要送到哪", "給我別人的成績"):
            with self.subTest(message=message):
                self.assertIsNone(fixed_reply(message))

    def test_small_talk_from_gemini_may_not_state_facts_or_claim_actions(self):
        self.assertEqual("辛苦了。先睡一覺再說。", small_talk("辛苦了！先睡一覺再說。"))
        for reply in ("你還差 89 學分。", "我已經幫你保存了。", "保證會過。", "", None, "好" * 161):
            with self.subTest(reply=reply):
                self.assertEqual(FALLBACK_TALK, small_talk(reply))

    def test_gemini_routes_small_talk_and_limits_to_the_chat(self):
        base = {"choices": [], "question": "", "course": "", "reply": "", "limit": ""}
        result, _ = self.route("打工好累", {**base, "intent": "small_talk", "reply": "聽起來真的很累。"})
        self.assertEqual(("replied", "聽起來真的很累。"), (result["route"]["status"], result["route"]["message"]))
        result, _ = self.route("去系統上按確認", {**base, "intent": "cannot_do", "limit": "enroll"})
        self.assertEqual(LIMIT_REPLIES["enroll"], result["route"]["message"])
        result, _ = self.route("去系統上按確認", {**base, "intent": "cannot_do", "limit": "x"})
        self.assertEqual("needs_clarification", result["route"]["status"])

    def test_a_self_introduced_name_is_redacted(self):
        text, found = redact("我叫王小明，我適合修什麼課？")
        self.assertEqual(("我叫[姓名]，我適合修什麼課？", ["[姓名]"]), (text, found))
        for message in ("我叫外送，晚點再聊", "這門課的老師叫什麼", "我叫高中同學一起修"):
            self.assertEqual((message, []), redact(message))


if __name__ == "__main__":
    unittest.main()
