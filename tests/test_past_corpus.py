import unittest

from fastapi.testclient import TestClient

from nutn_agent.past_corpus import past_sources
from nutn_agent.web import answer_question, app

ROBOT = "past:NN1193"


class PastCorpusTests(unittest.TestCase):
    def test_every_chunk_names_the_term_it_comes_from(self):
        cards, chunks = past_sources()
        terms = {card["source_id"]: card["term"] for card in cards}
        self.assertTrue(chunks)
        for chunk in chunks:
            self.assertEqual(terms[chunk["source_id"]], chunk["source_version"])
            self.assertIn(chunk["source_version"], chunk["text"])
            for aspect in chunk["supported_aspects"]:
                # A claim is quoted as evidence, so it has to be the source's own words.
                self.assertIn(chunk["claims"][aspect], chunk["text"])

    def test_grading_question_is_answered_with_citations_from_the_past_syllabus(self):
        result = answer_question("智慧型機器人的評分標準是什麼，期末怎麼給分？", "offline", ROBOT, "langgraph")
        self.assertEqual("answered", result["status"])
        for part in ("作業撰寫 50%", "個人口頭報告 20%", "Oral Presentation"):
            self.assertIn(part, result["answer"])
        self.assertTrue(result["retrieval"]["citations"])
        self.assertTrue(all(row["source_version"] == "114-2" for row in result["retrieval"]["citations"]))

    def test_a_question_the_syllabus_does_not_cover_stops_at_the_evidence_gate(self):
        result = answer_question("那期末會用到 Unity 操作機器手臂嗎？", "offline", ROBOT, "langgraph")
        self.assertEqual("insufficient_evidence", result["status"])
        self.assertEqual(["project_format"], result["retrieval"]["missing_aspects"])
        self.assertTrue(result["retrieval"]["candidates"], "the trace still lists what was retrieved")
        nodes = [(node["name"], node["status"]) for node in result["orchestration"]["nodes"]]
        self.assertEqual(("evidence_gate", "insufficient_evidence"), nodes[-1])
        self.assertFalse(result["generation"]["llm_actually_called"])
        self.assertEqual("past-syllabi-v1", result["retrieval"]["index_version"])

    def test_grading_note_is_retrieved_when_the_table_is_empty(self):
        cards, _ = past_sources()
        combinatorics = next(card["course_id"] for card in cards if card["course_title"] == "組合數學")
        result = answer_question("組合數學怎麼評分？", "offline", combinatorics, "langgraph")
        self.assertEqual("answered", result["status"])
        self.assertIn("單元測驗 1 : 25%", result["answer"])


class PastCourseAskTests(unittest.TestCase):
    def test_course_page_answers_a_past_course_through_rag(self):
        client = TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100))
        meta = client.get("/api/meta").json()
        robot = next(row for row in meta["courses"] if row["title"] == "智慧型機器人")
        self.assertEqual(["112-1", "113-1", "114-2"], robot["past_terms"])
        response = client.post("/api/ask", json={"question": "評分方式是什麼？", "course_id": robot["course_id"]},
                               headers={"Origin": "http://127.0.0.1:8765"})
        self.assertEqual(200, response.status_code, response.text)
        body = response.json()
        self.assertEqual("answered", body["status"])
        self.assertIn("作業撰寫 50%", body["answer"])
        self.assertIn("read_course", [node["name"] for node in body["orchestration"]["nodes"]])
        self.assertEqual("read_course_data", body["tool_use"]["tool"])


class PastCoursePlanningTests(unittest.TestCase):
    def test_a_past_elective_can_be_scheduled_in_a_term_it_was_offered(self):
        from nutn_agent.semester_planner import build_semester_plan
        plan = build_semester_plan({"requirement_checklist": [], "progress": {}}, term_count=2,
                                   start_term="115-2", selected_course_ids=[ROBOT])
        first = plan["terms"][0]
        self.assertEqual("115-2", first["term"])
        robot = next(course for course in first["courses"] if course["title"] == "智慧型機器人")
        self.assertEqual("114-2", robot["source"]["version"])
        self.assertEqual([ROBOT], plan["selected_course_ids"])
