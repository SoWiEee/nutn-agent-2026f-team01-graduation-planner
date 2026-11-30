"""Prepare a blinded review of two advisor drafts using fixed synthetic prompts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
from pathlib import Path

from scripts.verify_advisor_skill import SKILL, TEMPERATURE, instruction, run_case
from nutn_agent.generation import (
    DEFAULT_GEMINI_ENTERPRISE_LOCATION,
    DEFAULT_GEMINI_MODEL,
    _create_agent_platform_client,
    _load_setting,
)

CASE_IDS = ("E07", "E05", "E13", "E09")
FILES = ("SKILL.md", "references/exploration.md", "references/learning-choices.md")


def write_json(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def review_steps(result: dict) -> list[dict]:
    rows = []
    for step in result["steps"]:
        answer = step.get("answer", "")
        allowed = {row["id"] for row in step["host_context"].get("evidence", [])}
        cited = set(re.findall(r"\[([a-zA-Z0-9_-]+)\]", answer))
        rows.append({
            "request_status": step["request_status"],
            "answer": answer,
            "unknown_citation_ids": sorted(cited - allowed),
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True, help="Baseline skill directory")
    parser.add_argument("--candidate", type=Path, default=SKILL, help="Candidate skill directory")
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    parser.add_argument("--live", action="store_true", help="Authorize the fixed ADC Gemini run")
    args = parser.parse_args()
    variants = {"baseline": args.baseline, "candidate": args.candidate}
    cases_path = SKILL / "evaluation-cases.json"
    index = {case["id"]: case for case in json.loads(cases_path.read_text(encoding="utf-8"))}
    cases = [index[name] for name in CASE_IDS]
    hashes = {
        name: {file: hashlib.sha256((root / file).read_bytes()).hexdigest() for file in FILES}
        for name, root in variants.items()
    }
    pairs = [
        (case, [name for name in variants])
        for case in cases
    ]
    random = secrets.SystemRandom()
    for case, order in pairs:
        random.shuffle(order)
        for name in order:
            for step in case["steps"]:
                instruction(case, step.get("host_context", {}), variants[name])
    if args.live and hashes["baseline"] == hashes["candidate"]:
        parser.error("Baseline and candidate are identical; provide a distinct draft before spending Gemini quota.")
    model = _load_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    project = _load_setting("GOOGLE_CLOUD_PROJECT") if args.live else None
    if args.live and not project:
        parser.error("GOOGLE_CLOUD_PROJECT is required for --live.")
    budget = 2 * sum(len(case["steps"]) for case in cases)
    args.output.mkdir(parents=True, exist_ok=False)
    client = None
    failed = False
    review = []
    key = {}
    try:
        if project:
            location = _load_setting("GOOGLE_CLOUD_LOCATION", DEFAULT_GEMINI_ENTERPRISE_LOCATION)
            client = _create_agent_platform_client(project, location, timeout_ms=20000)
        for case, order in pairs:
            answers = {}
            key[case["id"]] = dict(zip(("A", "B"), order))
            for label, name in key[case["id"]].items():
                result = run_case(case, client, model, skill=variants[name]) if client else None
                failed |= result is not None and result["acceptance_status"] == "LIVE_FAIL"
                answers[label] = review_steps(result) if result else []
            review.append({"case": case, "answers": answers})
    finally:
        if client:
            client.close()
    write_json(args.output / "review.json", {
        "model": model, "temperature": TEMPERATURE, "max_sdk_calls": budget,
        "status": "LIVE_FAIL" if failed else "AWAITING_BLIND_REVIEW" if args.live else "LIVE_NOT_RUN",
        "cases": review,
    })
    write_json(args.output / "answer-key.json", {
        "labels": key, "skill_sha256": hashes,
        "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
    })
    print(f"{len(review)} blinded pairs; at most {budget} SDK calls; {args.output / 'review.json'}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
