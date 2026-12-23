"""The local completion of a chat answer, without the web server or a model."""

import unittest
from unittest.mock import patch

from nutn_agent.finished_answer import finish_advice, finish_route, finish_team

RECORDS = {"status": "imported", "records": [{"title": "計算機圖學", "credits": 3, "record_status": "passed"}]}


def unread() -> dict:
    raise AssertionError("student records were read")


def route(intent: str, **extra) -> dict:
    return {"status": "routed", "choice": {"intent": intent}, "trace": {"private_data_read": False}, **extra}


class FinishedAnswerTests(unittest.TestCase):
    def test_records_stay_unread_when_the_answer_does_not_need_them(self):
        compare = route("course_compare")
        self.assertIs(compare, finish_route(compare, "比較兩門課", unread))
        self.assertEqual({"status": "handoff"}, finish_team({"status": "handoff"}, "你好", unread))
        self.assertEqual({"answer": "先聊聊", "matches": {"matches": []}},
                         finish_advice({"answer": "先聊聊", "matches": {"matches": []}}, unread))

    def test_a_taken_course_is_marked_and_the_read_is_logged(self):
        asked = route("course_question", course={"course_id": "computer-graphics", "title": "計算機圖學"})
        with patch("nutn_agent.finished_answer.taken_reason", return_value="已回報通過"):
            result = finish_team({"route": asked, "trace": {}}, "計算機圖學在學什麼", lambda: RECORDS)
        self.assertEqual("已回報通過", result["route"]["course"]["taken"])
        self.assertTrue(result["route"]["trace"]["private_data_read"])
        self.assertTrue(result["trace"]["student_records_read"])

    def test_graduation_progress_is_answered_here_and_joins_the_assignments(self):
        asked = {"route": route("graduation_progress"), "assignments": [{"agent_id": "coordinator"}],
                 "trace": {"elapsed_ms": 5.0}}
        with patch("nutn_agent.finished_answer.graduation_answer", return_value="還差 3 學分"), \
                patch("nutn_agent.finished_answer.get_preferences", return_value={"entry_year": 112}), \
                patch("nutn_agent.finished_answer.gaps_payload", return_value={}) as gaps:
            result = finish_team(asked, "我還差哪些畢業要求？", lambda: RECORDS)
        gaps.assert_called_once_with(RECORDS, 112)
        self.assertEqual("還差 3 學分", result["answer"])
        self.assertEqual(["coordinator", "degree_progress"], [row["agent_id"] for row in result["assignments"]])
        self.assertEqual(result["assignments"], result["trace"]["assignments"])


if __name__ == "__main__":
    unittest.main()
