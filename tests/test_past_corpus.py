import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from nutn_agent.past_corpus import exam_free, homework_free, past_sources
from nutn_agent.past_offerings import past_courses, past_elective_candidates, usual_semester
from nutn_agent.web import answer_question, app

ROOT = Path(__file__).resolve().parents[1]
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


    def test_required_and_recent_courses_are_answered_but_not_recommended(self):
        cards = {card["course_title"]: card for card in past_sources()[0]}
        for title, term, part in (("計算機網路", "114-2", "實驗實作 30%"), ("線性代數", "114-2", "期中考 35%"),
                                  ("程式設計(一)", "112-1", "小考 40%"), ("量子計算", "114-1", "紙筆考試或測驗 50%")):
            with self.subTest(title=title):
                self.assertEqual(term, cards[title]["term"])
                result = answer_question(f"{title}怎麼評分？", "offline", cards[title]["course_id"], "langgraph")
                self.assertEqual("answered", result["status"])
                self.assertIn(part, result["answer"])
        self.assertEqual("必修", cards["計算機網路"]["category"])
        self.assertIn("待確認", cards["量子計算"]["category"])
        candidates = {course["title"] for course in past_elective_candidates()}
        self.assertFalse(candidates & {"計算機網路", "線性代數", "量子計算", "機器學習"})
        self.assertEqual(len(cards), len({card["course_id"] for card in cards.values()}))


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
    def test_every_course_this_term_answers_from_its_full_syllabus(self):
        from nutn_agent.web import answer_question
        saved = json.loads((ROOT / "data/planning/current_syllabi.json").read_text(encoding="utf-8"))["courses"]
        registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))["sources"]
        self.assertEqual({row["course_title"]: row["original_url"] for row in registry},
                         {row["title"]: row["url"] for row in saved})
        ids = {row["course_title"]: row["course_id"] for row in registry}
        for row in saved:
            with self.subTest(title=row["title"]):
                grading = answer_question("這門課怎麼評分", course_id=ids[row["title"]])
                self.assertEqual("answered", grading["status"])
                for item in row["grading"]:
                    self.assertIn(f"{item['percent']}%", grading["answer"])
                weekly = answer_question("每週進度是什麼", course_id=ids[row["title"]])
                self.assertEqual("answered", weekly["status"])
                for unit in row["units"]:
                    self.assertIn(f"第 {unit['week']} 週", weekly["answer"])

    def test_a_past_elective_can_be_scheduled_in_a_term_it_was_offered(self):
        from nutn_agent.semester_planner import build_semester_plan
        plan = build_semester_plan({"requirement_checklist": [], "progress": {}}, term_count=2,
                                   start_term="115-2", selected_course_ids=[ROBOT])
        first = plan["terms"][0]
        self.assertEqual("115-2", first["term"])
        robot = next(course for course in first["courses"] if course["title"] == "智慧型機器人")
        self.assertEqual("114-2", robot["source"]["version"])
        self.assertEqual([ROBOT], plan["selected_course_ids"])

    def test_choosing_a_past_required_course_does_not_plan_it_twice(self):
        # 數位系統實驗 counts 2 credits in the 112 table but ran with 3 in 114-2.
        from nutn_agent.semester_planner import build_semester_plan
        required = [course for course in past_courses() if course["category"] == "professional_required"]
        self.assertIn("數位系統實驗", {course["title"] for course in required})
        for course in required:
            for status, expected in (("no_matching_record", ["professional_required"]), ("reported_passed", []),
                                     ("in_progress", [])):
                for policy in ("required_first", "selected_first"):
                    with self.subTest(title=course["title"], status=status, policy=policy):
                        records = {"progress": {}, "requirement_checklist": [
                            {"code": course["course_id"].removeprefix("past:"), "title": course["title"],
                             "credits": course["credits"], "category": "professional_required", "status": status}]}
                        plan = build_semester_plan(records, term_count=4, start_term="115-2",
                                                   selected_course_ids=[course["course_id"]], priority_policy=policy)
                        planned = [row for part in (plan["unscheduled"], *(term["courses"] for term in plan["terms"]))
                                   for row in part if row["title"] == course["title"]]
                        self.assertEqual(expected, [row["category"] for row in planned])

    def test_weekly_question_covers_the_whole_term_for_every_past_course(self):
        for card in past_sources()[0]:
            with self.subTest(title=card["course_title"]):
                result = answer_question(card["course_title"] + "每週進度", "offline", card["course_id"], "langgraph")
                self.assertEqual("answered", result["status"])
                self.assertIn("第 1 週", result["answer"])

    def test_exam_and_homework_filters_read_the_whole_grading(self):
        for title in ("計算機圖學", "深度學習", "代理式人工智慧工程", "智慧型機器人"):
            self.assertTrue(exam_free(title), title)
        for title in ("區塊鏈原理與應用", "資料探勘", "電腦對局", "產業專題講座", "資料庫系統", "演算法", "數位系統", "雲端計算", "組合數學", "沒有這門課"):
            self.assertFalse(exam_free(title), title)
        self.assertTrue(homework_free("計算機組織"))
        for title in ("資料庫系統", "代理式人工智慧工程", "網路程式設計", "電腦對局", "沒有這門課"):
            self.assertFalse(homework_free(title), title)

    def test_usual_semester_reports_history_only(self):
        self.assertIn("只在上學期開過", usual_semester("計算機圖學"))
        self.assertIn("只在下學期開過", usual_semester("軟體工程"))
        self.assertIn("上、下學期都開過", usual_semester("深度學習"))
        self.assertEqual("沒有開課紀錄", usual_semester("沒有這門課"))
