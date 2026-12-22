import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from nutn_agent.agent_routing import route_request
from nutn_agent.central_agent import coordinate
from nutn_agent.chat_replies import CRISIS_REPLY, FALLBACK_TALK, LIMIT_REPLIES, fixed_reply, small_talk
from nutn_agent.gemini_gateway import Settings
from nutn_agent.privacy import redact


class ChatReplyTests(unittest.TestCase):
    def route(self, message, payload, context=""):
        """Coordinate one message with a stubbed Gemini; returns the result and the prompts it saw."""
        prompts = []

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
            return coordinate(message, context=context, gemini_enabled=True, advisor=None), prompts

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

    def test_greetings_are_answered_without_a_menu(self):
        for message in ("嗨", "哈哈謝謝你", "你是誰？你可以幫我做什麼？"):
            with self.subTest(message=message):
                route = route_request(message)
                self.assertEqual(("replied", []), (route["status"], route["choices"]))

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
