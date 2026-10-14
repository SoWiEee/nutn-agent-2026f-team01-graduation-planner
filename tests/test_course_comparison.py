import json
import unittest
from pathlib import Path

from nutn_agent.course_comparison import compare_courses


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
        corpus = json.loads((DATA / "corpus.json").read_text(encoding="utf-8"))["chunks"]
        chunks = {item["chunk_id"]: item for item in corpus}

        self.assertTrue(graphics["aspect_coverage"]["assessment"])
        self.assertFalse(calculus["aspect_coverage"]["assessment"])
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

    def test_requires_two_to_four_distinct_indexed_courses(self):
        for ids in ([], ["computer-graphics"], ["computer-graphics"] * 5,
                    ["computer-graphics", "computer-graphics"], ["computer-graphics", "unknown"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                compare_courses(ids)


if __name__ == "__main__":
    unittest.main()
