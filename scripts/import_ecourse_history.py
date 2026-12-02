"""Refresh public NUTN CSIE undergraduate offering history from eCourse."""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener
from http.cookiejar import CookieJar


ROOT = Path(__file__).resolve().parents[1]
URL = "https://ecourse.nutn.edu.tw/public/tea_preview_list.aspx"
DEFAULT_OUTPUT = ROOT / "data/planning/course_offerings_history.json"
DEFAULT_TERMS = ("112,1,N", "112,2,N", "113,1,N", "113,2,N", "114,1,N", "114,2,N", "115,1,N")


class _HiddenFields(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.values: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "input":
            return
        fields = dict(attrs)
        name = fields.get("name")
        if (fields.get("type") or "").lower() == "hidden" and name:
            self.values[name] = fields.get("value") or ""


def hidden_fields(page: str) -> dict[str, str]:
    parser = _HiddenFields()
    parser.feed(page)
    if "__VIEWSTATE" not in parser.values or "__EVENTVALIDATION" not in parser.values:
        raise ValueError("eCourse page is missing its form state.")
    return parser.values


class _OfferingRows(HTMLParser):
    def __init__(self, term: str) -> None:
        super().__init__()
        self.term = term
        self.table_depth = 0
        self.found_table = False
        self.in_term_select = False
        self.selected_term = None
        self.row: list[dict[str, Any]] | None = None
        self.cell: dict[str, Any] | None = None
        self.offerings: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        if tag == "select" and fields.get("name") == "Drop_syear_term":
            self.in_term_select = True
        elif tag == "option" and self.in_term_select and "selected" in fields:
            self.selected_term = fields.get("value")
        elif tag == "table":
            if self.table_depth:
                self.table_depth += 1
            elif "table_gray" in (fields.get("class") or "").split():
                self.table_depth = 1
                self.found_table = True
        elif self.table_depth == 1 and tag == "tr":
            self.row = []
        elif self.row is not None and tag == "td":
            self.cell = {"text": [], "href": None}
        elif self.cell is not None and tag == "a":
            href = fields.get("href") or ""
            detail = urlsplit(urljoin(URL, href))
            if detail.scheme == "https" and detail.netloc == "ecourse.nutn.edu.tw" and detail.path == "/public/tea_preview_detail.aspx":
                self.cell["href"] = detail.geturl()

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "td" and self.cell is not None and self.row is not None:
            self.cell["text"] = " ".join("".join(self.cell["text"]).split())
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self._add_row()
            self.row = None
        elif tag == "table" and self.table_depth:
            self.table_depth -= 1
        elif tag == "select" and self.in_term_select:
            self.in_term_select = False

    def _add_row(self) -> None:
        if self.row is None:
            return
        if len(self.row) < 5 or self.row[1]["text"] != "資訊工程學系":
            return
        title_cell, credit_cell = self.row[2], self.row[4]
        code = re.search(r"\[(\d{5,})\]\s*$", title_cell["text"])
        credits = re.fullmatch(r"\d+(?:\.\d+)?", credit_cell["text"])
        if not code or not credits or not title_cell["href"]:
            return
        self.offerings.append({
            "term": self.term,
            "course_code": code.group(1),
            "title": title_cell["text"][:code.start()].strip(),
            "credits": float(credits.group()) if "." in credits.group() else int(credits.group()),
            "detail_url": title_cell["href"],
        })


def parse_offerings(page: str, term: str) -> list[dict]:
    parser = _OfferingRows(term)
    parser.feed(page)
    if not parser.found_table:
        raise ValueError("eCourse page is missing the offering results table.")
    if parser.selected_term and term_label(parser.selected_term) != term:
        raise ValueError(f"eCourse returned {parser.selected_term} instead of {term}.")
    return parser.offerings


def term_label(term: str) -> str:
    return term.rsplit(",", 1)[0].replace(",", "-")


def fetch_term(opener, page: str, term: str) -> tuple[str, list[dict]]:
    form = hidden_fields(page)
    form.update({"__EVENTTARGET": "", "__EVENTARGUMENT": "", "Drop_syear_term": term, "Button2": "查詢"})
    request = Request(URL, data=urlencode(form).encode("utf-8"), headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": URL,
        "User-Agent": "NUTN graduation planner public course data refresh",
    })
    with opener.open(request, timeout=30) as response:
        refreshed_page = response.read().decode("utf-8")
    offerings = parse_offerings(refreshed_page, term_label(term))
    if not offerings:
        raise ValueError(f"No CSIE undergraduate offerings returned for {term}.")
    return refreshed_page, offerings


def fetch_history(terms: tuple[str, ...] = DEFAULT_TERMS) -> dict:
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    request = Request(URL, headers={"User-Agent": "NUTN graduation planner public course data refresh"})
    with opener.open(request, timeout=30) as response:
        page = response.read().decode("utf-8")

    offerings = []
    for index, term in enumerate(terms):
        page, rows = fetch_term(opener, page, term)
        offerings.extend(rows)
        if index + 1 < len(terms):
            time.sleep(0.5)
    return {
        "source": {"title": "NUTN eCourse public course list", "url": URL},
        "retrieved_at": date.today().isoformat(),
        "covered_terms": [term_label(term) for term in terms],
        "status": "partial_verified",
        "limitations": [
            "Records contain public undergraduate course offerings only; instructor, schedule, and student data are excluded.",
            "Offering history describes listed past terms and does not guarantee future offerings or cohort credit recognition.",
            "Different course codes with similar titles remain separate until an official equivalency is confirmed.",
        ],
        "offerings": offerings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--terms", nargs="+", default=list(DEFAULT_TERMS), help="eCourse term values, for example 114,1,N")
    args = parser.parse_args()
    data = fetch_history(tuple(args.terms))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(data['offerings'])} public course offerings across {len(data['covered_terms'])} terms to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
