import json
import unittest
from pathlib import Path

from nutn_agent.course_comparison import compare_courses
from nutn_agent.past_corpus import with_current


DATA = Path(__file__).resolve().parents[1] / "data"


class CourseComparisonTests(unittest.TestCase):
    def test_offering_facts_and_only_verified_112_mapping(self):
        result = compare_courses(["computer-graphics", "data-mining", "data-structures"])
        graphics, mining, structures = result["courses"]
        registry = {item["course_id"]: item for item in json.loads((DATA / "source_registry.json").read_text(encoding="utf-8"))["sources"]}

        self.assertEqual(["computer-graphics", "data-mining", "data-structures"], [item["course_id"] for item in result["courses"]])
        for item in result["courses"]:
            source = registry[item["course_id"]]
            self.assertEqual((source["course_title"], source["course_code"], source["credits"], source["category"], source["term"]),
                             (item["title"], item["offering_code"], item["credits"], item["category"], item["term"]))
            self.assertEqual(source["original_url"], item["source"]["url"])
        self.assertEqual("verified", graphics["rule_mapping"]["status"])
        self.assertEqual("professional_elective", graphics["rule_mapping"]["requirement"])
        self.assertEqual("NN1040", graphics["rule_mapping"]["curriculum_code"])
        self.assertEqual("unresolved", mining["rule_mapping"]["status"])
        self.assertNotIn("curriculum_code", mining["rule_mapping"])
        self.assertEqual("professional_required", structures["rule_mapping"]["requirement"])
        self.assertEqual("NN1018", structures["rule_mapping"]["curriculum_code"])

    def test_aspect_coverage_and_evidence_are_tied_to_official_sources(self):
        result = compare_courses(["computer-graphics", "calculus-i"])
        graphics, calculus = result["courses"]
        self.assertEqual(result["history_terms"], ["112-1", "112-2", "113-1", "113-2", "114-1", "114-2", "115-1"])
        self.assertTrue(result["history_source"]["url"].startswith("https://ecourse.nutn.edu.tw/"))
        self.assertTrue(graphics["historical_offerings"])
        self.assertTrue(all("same_code_as_current" in item for item in graphics["historical_offerings"]))
        corpus, registry = (json.loads((DATA / name).read_text(encoding="utf-8"))
                            for name in ("corpus.json", "source_registry.json"))
        chunks = {item["chunk_id"]: item for item in with_current(corpus, registry)["chunks"]}

        self.assertTrue(graphics["aspect_coverage"]["assessment"])
        self.assertTrue(calculus["aspect_coverage"]["assessment"])
        self.assertEqual(set(result["aspects"]), set(graphics["aspect_coverage"]))
        self.assertEqual(set(result["aspects"]), set(calculus["aspect_coverage"]))
        for item in result["courses"]:
            self.assertTrue(item["evidence"])
            for evidence in item["evidence"]:
                original = chunks[evidence["chunk_id"]]
                self.assertEqual(item["source"]["source_id"], evidence["source_id"])
                self.assertEqual((original["locator"], original["text"], original["supported_aspects"]),
                                 (evidence["locator"], evidence["text"], evidence["supported_aspects"]))
                self.assertTrue(evidence["locator"])
            self.assertTrue(item["source"]["url"].startswith("https://ecourse.nutn.edu.tw/"))
            self.assertTrue(item["rule_mapping"]["citation"]["url"].startswith("https://academic.nutn.edu.tw/"))

    def test_every_earlier_course_is_compared_by_its_own_syllabus(self):
        from nutn_agent.past_corpus import past_sources
        cards, chunks = past_sources()
        for card in cards:
            with self.subTest(title=card["course_title"]):
                past, current = compare_courses([card["course_id"], "computer-graphics"])["courses"]
                self.assertEqual((True, False), (past["past"], current["past"]))
                self.assertEqual((card["term"], card["original_url"]), (past["term"], past["source"]["url"]))
                self.assertEqual({chunk["chunk_id"] for chunk in chunks if chunk["source_id"] == card["source_id"]},
                                 {item["chunk_id"] for item in past["evidence"]})
                self.assertIn(card["term"], {row["term"] for row in past["historical_offerings"]})

    def test_a_run_with_other_credits_is_shown(self):
        lab = compare_courses(["past:NN1067", "past:NN1024"])["courses"][0]
        self.assertEqual((2, 3), (lab["credits"], lab["offered_credits"]))
        self.assertEqual("professional_required", lab["rule_mapping"]["requirement"])
        self.assertEqual({"112-2": 2, "113-2": 2, "114-2": 3},
                         {row["term"]: row["credits"] for row in lab["historical_offerings"]})

    def test_a_course_the_table_does_not_list_stays_unresolved(self):
        from nutn_agent.past_offerings import past_courses
        course_id = next(row["course_id"] for row in past_courses() if row["title"] == "量子計算")
        self.assertEqual("unresolved", compare_courses([course_id, "past:NN1024"])["courses"][0]["rule_mapping"]["status"])

    def test_requires_two_to_four_distinct_indexed_courses(self):
        for ids in ([], ["computer-graphics"], ["computer-graphics"] * 5,
                    ["computer-graphics", "computer-graphics"], ["computer-graphics", "unknown"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                compare_courses(ids)


if __name__ == "__main__":
    unittest.main()
