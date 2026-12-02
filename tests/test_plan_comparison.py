import copy
import math
import unittest
from unittest.mock import patch
from uuid import uuid4

from nutn_agent.plan_comparison import compare_saved_plans, comparison_ids
from nutn_agent.semester_planner import apply_plan_assignments, build_semester_plan


def saved_plan(*, assignments=None, start="115-1", count=2, limit=24, entries=None):
    entries = entries if entries is not None else [("C1", "同名課程", 3), ("C2", "同名課程", 2), ("C3", "專題", 4)]
    records = {"requirement_checklist": [
        {"code": key, "title": title, "credits": credits, "category": "professional_required", "status": "no_matching_record"}
        for key, title, credits in entries
    ]}
    history = {"source": {"title": "Synthetic history", "url": "https://example.test/history"},
               "offerings": [{"term": f"114-{season}", "course_code": key, "title": title,
                              "credits": credits, "detail_url": "https://example.test/course"}
                             for key, title, credits in entries for season in (1, 2)]}
    # Empty candidates still require an independently valid history.
    if not entries:
        history["offerings"] = [{"term": "114-1", "course_code": "unused", "title": "未選課程",
                                "credits": 3, "detail_url": "https://example.test/course"}]
    options: dict = {"start_term": start, "term_count": count, "max_credits": limit, "completed_course_ids": []}
    snapshot = build_semester_plan(records, history=history, **options)
    assignments = assignments or {}
    snapshot = apply_plan_assignments(snapshot, assignments)
    return {"id": str(uuid4()), "title": "合成計畫", "revision": 1, "stale": False,
            "basis_version": snapshot["basis_version"], "options": options,
            "assignments": assignments, "snapshot": snapshot}


class PlanComparisonTests(unittest.TestCase):
    def test_identical_plans_have_zero_differences_and_do_not_generate_or_mutate(self):
        a = saved_plan()
        original = copy.deepcopy(a)
        with patch("nutn_agent.plan_store.build_semester_plan", side_effect=AssertionError("No rebuilding")):
            result = compare_saved_plans(a, a)
        self.assertEqual(0, result["difference_count"])
        self.assertEqual({"unchanged"}, {row["type"] for row in result["courses"]})
        self.assertEqual(original, a)

    def test_course_keys_distinguish_same_title_and_detect_moves(self):
        a = saved_plan()
        b = saved_plan(assignments={"professional_required:C1": "115-2"})
        result = compare_saved_plans(a, b)
        rows = {row["course_key"]: row for row in result["courses"]}
        self.assertEqual("moved", rows["professional_required:C1"]["type"])
        self.assertEqual("unchanged", rows["professional_required:C2"]["type"])
        self.assertEqual(("115-1", "115-2"), (rows["professional_required:C1"]["term_a"], rows["professional_required:C1"]["term_b"]))

    def test_added_removed_and_unscheduled_presence_are_distinct(self):
        a = saved_plan(entries=[("C1", "甲", 3)])
        b = saved_plan(entries=[("C2", "乙", 3)], assignments={"professional_required:C2": None})
        rows = compare_saved_plans(a, b)["courses"]
        self.assertEqual(["only_a", "only_b"], [row["type"] for row in rows])
        self.assertIsNone(rows[1]["term_a"])
        self.assertIsNone(rows[1]["term_b"])
        self.assertFalse(rows[1]["present_a"])
        self.assertTrue(rows[1]["present_b"])

    def test_scheduled_unscheduled_transitions_both_directions(self):
        a = saved_plan(assignments={"professional_required:C1": None, "professional_required:C2": "115-2"})
        b = saved_plan(assignments={"professional_required:C2": None})
        rows = compare_saved_plans(a, b)["courses"]
        self.assertEqual(["scheduled", "unscheduled", "unchanged"], [row["type"] for row in rows])
        self.assertEqual(1, compare_saved_plans(a, b)["plan_a"]["unscheduled_count"])

    def test_credit_statistics_use_population_standard_deviation(self):
        a = saved_plan(assignments={"professional_required:C3": "115-2"})
        result = compare_saved_plans(a, a)["plan_a"]
        self.assertEqual([5, 4], [term["credits"] for term in result["terms"]])
        for field, expected in (("total_credits", 9), ("average_credits", 4.5),
                                ("maximum_credits", 5), ("minimum_credits", 4), ("population_stddev", .5)):
            self.assertAlmostEqual(expected, result[field])

    def test_single_term_and_zero_credit_terms_are_finite(self):
        for count in (1, 2, 8):
            with self.subTest(count=count):
                a = saved_plan(count=count, entries=[])
                result = compare_saved_plans(a, a)["plan_a"]
                self.assertEqual(count, len(result["terms"]))
                self.assertEqual(0, result["population_stddev"])
                self.assertEqual(0, result["minimum_credits"])
                self.assertTrue(math.isfinite(result["average_credits"]))

    def test_different_horizons_never_fill_missing_terms_with_zero(self):
        a = saved_plan(start="115-1", count=1, entries=[])
        b = saved_plan(start="115-2", count=2, limit=15, entries=[])
        result = compare_saved_plans(a, b)
        self.assertFalse(result["same_horizon"])
        self.assertEqual({"basis_mismatch", "start_mismatch", "length_mismatch", "limit_mismatch"},
                         {warning["code"] for warning in result["warnings"]})
        self.assertEqual([{"term": "115-1", "credits_a": 0, "credits_b": None},
                          {"term": "115-2", "credits_a": None, "credits_b": 0},
                          {"term": "116-1", "credits_a": None, "credits_b": 0}], result["term_comparison"])

    def test_stale_does_not_reject_original_snapshot(self):
        a = saved_plan()
        a["stale"] = True
        result = compare_saved_plans(a, a)
        self.assertEqual(0, result["difference_count"])
        self.assertEqual({"stale_a", "stale_b"}, {row["code"] for row in result["warnings"]})
        self.assertTrue(all("不代表整份計畫錯誤" in row["message"] for row in result["warnings"]))

    def test_metadata_conflict_preserves_both_credit_values(self):
        a = saved_plan(entries=[("C1", "舊課名", 3)])
        b = saved_plan(entries=[("C1", "新課名", 4)])
        result = compare_saved_plans(a, b)
        row = result["courses"][0]
        self.assertIsNone(row["credits"])
        self.assertEqual((3, 4), (row["credits_a"], row["credits_b"]))
        self.assertTrue(row["metadata_changed"])
        self.assertEqual(1, result["difference_count"])

    def test_malformed_snapshots_are_rejected_without_mutation(self):
        original = saved_plan()
        mutations = [
            lambda p: p["snapshot"].update(terms=[]),
            lambda p: p["snapshot"]["terms"][0].update(total_credits=100),
            lambda p: p["snapshot"]["terms"][0]["courses"].append(p["snapshot"]["terms"][0]["courses"][0]),
            lambda p: p.update(assignments={"professional_required:C1": None}),
            lambda p: p["snapshot"]["terms"][0]["courses"][0].update(credits=float("nan")),
            lambda p: p["options"].update(term_count=True),
            lambda p: p["snapshot"].pop("verification"),
        ]
        for mutate in mutations:
            a = copy.deepcopy(original)
            mutate(a)
            before = copy.deepcopy(a)
            with self.subTest(mutation=mutate), self.assertRaisesRegex(ValueError, "快照或安排無效"):
                compare_saved_plans(a, original)
            self.assertEqual(repr(before), repr(a))

    def test_request_requires_exact_keys_and_canonical_uuid_strings(self):
        a, b = str(uuid4()), str(uuid4())
        self.assertEqual((a, b), comparison_ids({"plan_a_id": a, "plan_b_id": b}))
        for payload in (None, [], {}, {"plan_a_id": a}, {"plan_a_id": a, "plan_b_id": b, "extra": 1},
                        {"plan_a_id": True, "plan_b_id": b}, {"plan_a_id": "../private", "plan_b_id": b}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                comparison_ids(payload)
