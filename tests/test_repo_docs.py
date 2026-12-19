"""Facts the docs state, checked against the files they describe."""

import json
import re
from urllib.parse import unquote
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", ROOT / "assets/README.md", ROOT / "frontend/README.md",
        ROOT / "frontend/public/fonts/README.md", *sorted((ROOT / "docs").glob("*.md"))]


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class RepoDocsTest(unittest.TestCase):
    def test_relative_links_resolve(self):
        broken = []
        for doc in DOCS:
            for target in re.findall(r"\]\(([^)\s]+)\)", doc.read_text(encoding="utf-8")):
                path = unquote(target.split("#")[0])
                if path and not re.match(r"[a-z]+:", path) and not (doc.parent / path).exists():
                    broken.append(f"{doc.relative_to(ROOT)} -> {target}")
        self.assertEqual(broken, [])

    def test_graduation_rule_minimums_add_up(self):
        rules = load("data/planning/graduation_rules_112.json")
        credits = rules["credit_requirements"]
        parts = ["general_education", "college_core", "professional_required",
                 "professional_elective", "free_elective"]
        self.assertEqual(sum(credits[p]["minimum_credits"] for p in parts),
                         credits["minimum_total"]["credits"])
        required = rules["required_professional_courses"]["courses"]
        self.assertEqual(sum(c["credits"] for c in required), credits["professional_required"]["minimum_credits"])
        self.assertEqual((len(required), len(rules["professional_elective_courses"])), (27, 35))

    def test_data_counts_quoted_in_docs(self):
        self.assertEqual(len(load("data/source_registry.json")["sources"]), 23)
        self.assertEqual(len(load("data/planning/course_offerings_history.json")["offerings"]), 219)

    @unittest.skipUnless((ROOT / "DESIGN.md").exists(), "DESIGN.md is optional")
    def test_design_md_tokens_exist_in_tokens_css(self):
        front = (ROOT / "DESIGN.md").read_text(encoding="utf-8").split("---")[1]
        tokens = (ROOT / "frontend/src/styles/tokens.css").read_text(encoding="utf-8").lower()
        values = re.findall(r'"(#[0-9a-fA-F]{3,8})"', front) + re.findall(r'(?:sm|md): "(\d+px)"', front)
        self.assertTrue(values)
        self.assertEqual([v for v in values if v.lower() not in tokens], [])


if __name__ == "__main__":
    unittest.main()
