"""Save the latest public syllabus of each department elective that has no syllabus this term.

Reads the public eCourse preview page of the most recent offering and keeps only the sections a
student asks about: objectives, prerequisites, weekly units, textbooks and grading.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.past_offerings import past_elective_candidates  # noqa: E402

DEFAULT_OUTPUT = ROOT / "data/planning/past_syllabi.json"


def page_lines(page: str) -> list[str]:
    text = re.sub(r"(?is)<(script|style).*?</\1>", "", page)
    text = re.sub(r"(?i)<br\s*/?>|</(td|tr|p|div|li|th)>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]


def _section(lines: list[str], start: str, end: str) -> list[str]:
    try:
        first = next(i for i, line in enumerate(lines) if line.startswith(start))
    except StopIteration:
        return []
    rest = lines[first + 1:]
    stop = next((i for i, line in enumerate(rest) if line.startswith(end)), len(rest))
    return rest[:stop]


def parse_syllabus(page: str) -> dict:
    lines = page_lines(page)
    weeks = _section(lines, "課程大綱", "單一課程對應校能力指標")
    weeks = weeks[next((i + 1 for i, line in enumerate(weeks) if line.startswith("評量方式")), 0):]
    units = []
    for i, line in enumerate(weeks):
        if re.fullmatch(r"\d{1,2}", line) and i + 1 < len(weeks):
            units.append({"week": int(line), "unit": weeks[i + 1],
                          "notes": []})
        elif units and line != units[-1]["unit"]:
            units[-1]["notes"].append(line)
    grading_lines = _section(lines, "成績評量方式 Grading", "成績評量方式補充說明")
    grading = []
    for i, line in enumerate(grading_lines):
        match = re.fullmatch(r"(\d{1,3}) ?%", line)
        if match and i and not grading_lines[i - 1].startswith(("總和", "百分比")):
            grading.append({"item": grading_lines[i - 1], "percent": int(match.group(1))})
    books = [line for line in _section(lines, "教科書或參考用書", "※")
             if line not in {"館藏書名 Library Books", "備註 Remarks"}]
    return {
        "objectives": " ".join(_section(lines, "課程目標", "先修")),
        "prerequisites": " ".join(_section(lines, "先修", "彈性教學規劃")),
        "units": units,
        "textbooks": books,
        "grading": grading,
        "grading_note": " ".join(_section(lines, "成績評量方式補充說明", "課程大綱補充資料")),
    }


def fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (course-planner syllabus import)"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    courses = []
    for course in past_elective_candidates():
        record = {"title": course["title"], "credits": course["credits"], "term": course["term"],
                  "url": course["url"]}
        try:
            record.update(parse_syllabus(fetch(course["url"])))
        except OSError as error:
            record["error"] = type(error).__name__
        courses.append(record)
        print(f"{course['title']} {course['term']}: {len(record.get('units', []))} units, "
              f"{len(record.get('grading', []))} grading items")
        time.sleep(1)
    args.output.write_text(json.dumps({
        "source": "國立臺南大學 eCourse 公開課程大綱（每門課最近一次開課）",
        "retrieved_at": date.today().isoformat(),
        "validity": "只代表列出的那個學期；之後開課的內容與評分可能不同",
        "courses": courses,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
