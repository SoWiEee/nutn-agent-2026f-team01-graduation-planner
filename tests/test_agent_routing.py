import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.agent_routing import route_request
from nutn_agent.generation import GenerationError
from nutn_agent.web import answer_question, app


class AgentRoutingTests(unittest.TestCase):
    def test_supported_requests_route_to_existing_chains(self):
        cases = {
            "我已修的課還有哪些畢業要求要確認？": ("graduation_progress", "/graduation"),
            "幫我規劃未來一學期的課程": ("semester_plan", "/plan"),
            "我對資料分析有興趣，想培養相關能力": ("interest_exploration", "/advisor"),
            "計算機圖學的課綱有哪些主題？": ("course_question", "/courses"),
            "比較計算機圖學和資料結構": ("course_compare", "/courses"),
        }
        for question, (intent, destination) in cases.items():
            with self.subTest(question=question):
                response = route_request(question)
                self.assertEqual(response["status"], "routed")
                self.assertEqual(response["choice"]["intent"], intent)
                self.assertEqual(response["choice"]["destination"], destination)
                self.assertEqual(response["trace"]["phase"], "route")
                self.assertEqual(response["trace"]["model_requests"], 0)
                self.assertFalse(response["trace"]["private_data_read"])

    def test_comparisons_include_earlier_courses_in_the_order_named(self):
        for question, titles in {
            "比較計算機網路和作業系統": ["計算機網路", "作業系統"],
            "計網跟線代哪個先修比較好": ["計算機網路", "線性代數"],
            "比較邏輯設計和邏輯設計實驗": ["邏輯設計", "邏輯設計實驗"],
            "比較機率和線性代數": ["機率", "線性代數"],
            "機率與統計跟線性代數哪個比較難": ["機率與統計", "線性代數"],
            "資料結構和演算法哪個被當的機率和作業量比較高": ["資料結構", "演算法"],
            "compare Linear Algebra and Data Structures": ["線性代數", "資料結構"],
        }.items():
            with self.subTest(question=question):
                route = route_request(question)
                self.assertEqual("course_compare", route["choice"]["intent"])
                self.assertEqual(titles, [course["title"] for course in route["courses"]])

    def test_course_and_comparison_branches_match_only_indexed_courses(self):
        course = route_request("計算機圖學課綱")
        self.assertEqual(course["course"], {"course_id": "computer-graphics", "title": "計算機圖學"})
        comparison = route_request("比較計算機圖學和資料結構")
        self.assertEqual(
            {course["course_id"] for course in comparison["courses"]},
            {"computer-graphics", "data-structures"},
        )
        uncertain = route_request("我想了解資料結構和計算機圖學")
        self.assertEqual(uncertain["status"], "needs_clarification")
        self.assertEqual(
            {choice["intent"] for choice in uncertain["choices"]},
            {"course_question", "course_compare"},
        )

    def test_past_course_question_does_not_borrow_an_earlier_course(self):
        route = route_request("「智慧型機器人」這門課的評分標準是什麼，期末怎麼給分？",
                              "應該是偏向演算法與決策，想知道怎麼做路徑規劃")
        self.assertEqual("course_question", route["choice"]["intent"])
        self.assertEqual("智慧型機器人", route["course"]["title"])

    def test_named_past_course_wins_over_a_course_named_in_passing(self):
        route = route_request("好奇控制與演算法這類軟體邏輯。那我想知道「智慧型機器人」這門課的評分標準是什麼，期末怎麼給分？")
        self.assertEqual("course_question", route["choice"]["intent"])
        self.assertEqual("智慧型機器人", route["course"]["title"])
        self.assertTrue(route["course"]["course_id"].startswith("past:"))

    def test_a_question_about_a_known_course_does_not_drag_the_last_topic_along(self):
        question = "那我想知道「智慧型機器人」這門課的評分標準是什麼，期末怎麼給分？"
        route = route_request(question, "我想知道機器人怎麼運作的，有什麼課程推薦嗎？")
        self.assertEqual("智慧型機器人", route["course"]["title"])
        self.assertEqual(question, route["handoff_question"])

    def test_open_course_answers_this_course_questions_only(self):
        routed = route_request("這門課會學到什麼？", "", "computer-graphics")
        self.assertEqual(routed["status"], "routed")
        self.assertEqual(routed["course"], {"course_id": "computer-graphics", "title": "計算機圖學"})
        # A named course wins over the open one, and unrelated requests ignore it.
        named = route_request("資料結構課綱", "", "computer-graphics")
        self.assertEqual(named["course"]["course_id"], "data-structures")
        self.assertEqual(route_request("今天天氣如何？", "", "computer-graphics")["status"],
                         "needs_clarification")
        for invalid in ("not-a-course", 3):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                route_request("這門課會學到什麼？", "", invalid)

    def test_ambiguous_or_unsupported_request_stops_at_router(self):
        ambiguous = route_request("我想看畢業進度，並規劃下學期")
        self.assertEqual(ambiguous["status"], "needs_clarification")
        self.assertEqual(ambiguous["trace"]["stop_origin"], "router")
        self.assertEqual(
            {choice["intent"] for choice in ambiguous["choices"]},
            {"graduation_progress", "semester_plan"},
        )
        unsupported = route_request("今天的天氣如何？")
        self.assertEqual(unsupported["status"], "needs_clarification")
        self.assertEqual(len(unsupported["choices"]), 5)

    def test_bad_inputs_are_rejected_before_course_data_is_read(self):
        with patch("nutn_agent.agent_routing._course_matches") as match:
            for question in ("", " " * 3, "x" * 501, None):
                with self.subTest(question=question), self.assertRaises(ValueError):
                    route_request(question)
            match.assert_not_called()

    def test_course_branch_provider_failure_stops_after_one_attempt(self):
        routed = route_request("計算機圖學課綱有哪些主題？")
        with patch(
            "nutn_agent.web.generate",
            side_effect=GenerationError("synthetic provider failure", request_sent=True),
        ) as generate:
            result = answer_question(
                "計算機圖學課綱有哪些主題？",
                mode="gemini_enterprise",
                course_id=routed["course"]["course_id"],
            )
        self.assertEqual(result["status"], "generation_failed")
        self.assertEqual(result["orchestration"]["model_requests"], 1)
        self.assertEqual(result["orchestration"]["retries"], 0)
        generate.assert_called_once()

    def test_route_http_endpoint_is_local_same_origin_only(self):
        with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100)) as client:
            response = client.post(
                "/api/agent/route",
                json={"question": "計算機圖學的課綱有哪些主題？"},
                headers={"Origin": "http://127.0.0.1:8765", "sec-fetch-site": "same-origin"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["choice"]["intent"], "course_question")
            self.assertEqual(response.headers["cache-control"], "no-store")
            denied = client.post(
                "/api/agent/route",
                json={"question": "畢業進度"},
                headers={"Origin": "https://example.com"},
            )
            self.assertEqual(denied.status_code, 403)


if __name__ == "__main__":
    unittest.main()
