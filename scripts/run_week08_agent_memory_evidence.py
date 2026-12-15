"""Run one synthetic, public-catalog Gemini check for course-interest memory."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.course_recommendation import interest_matches
from nutn_agent.gemini_gateway import DEFAULT_GEMINI_MODEL
from nutn_agent.preferences import clear_preferences, get_saved_preferences, save_preferences


OUTPUT = ROOT / "artifacts" / "week08-agent-memory-live.json"
INITIAL_INTEREST = "偏好實作導向課程"
UPDATED_INTEREST = "I prefer hands-on courses about OpenGL, 3D graphics, and geometric transformations."
PREFERENCE_DEFAULTS = {
    "entry_year": 112,
    "interest": INITIAL_INTEREST,
    "max_credits": 18,
    "term_count": 4,
    "start_term": None,
}


def run() -> dict:
    with TemporaryDirectory(prefix="week08-memory-") as temp_dir:
        storage = Path(temp_dir) / "preferences.json"
        created = save_preferences(PREFERENCE_DEFAULTS, expected_version=0, storage=storage)
        before_update = get_saved_preferences(storage=storage)
        if before_update != PREFERENCE_DEFAULTS:
            raise RuntimeError("Preference did not survive a fresh read.")

        updated_values = {**PREFERENCE_DEFAULTS, "interest": UPDATED_INTEREST}
        updated = save_preferences(updated_values, expected_version=created["version"], storage=storage)
        recalled = get_saved_preferences(storage=storage)
        if recalled != updated_values:
            raise RuntimeError("Updated preference did not survive a fresh read.")

        result = interest_matches(recalled["interest"], mode="gemini_enterprise")
        matches = result["matches"]
        if not matches or any(not match.get("explanation") or not match.get("evidence") for match in matches):
            raise RuntimeError("Gemini did not return a course match with public syllabus evidence.")

        cleared = clear_preferences(expected_version=updated["version"], storage=storage)
        if get_saved_preferences(storage=storage) is not None:
            raise RuntimeError("Cleared preference was still readable.")

    usage = result.get("usage") or {}
    return {
        "status": "LIVE_PASS",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario": "synthetic course-interest preference, updated then recalled before Gemini ranking",
        "memory": {
            "created_and_reloaded": True,
            "updated_and_reloaded": True,
            "cleared_and_no_longer_readable": True,
            "temporary_storage_only": True,
            "final_version": cleared["version"],
        },
        "gemini": {
            "model": DEFAULT_GEMINI_MODEL,
            "mode": "gemini_enterprise",
            "requests": 1,
            "retries": 0,
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "validated_public_matches": len(matches),
            "all_matches_have_syllabus_evidence": True,
            "synthetic_interest_sha256": hashlib.sha256(UPDATED_INTEREST.encode("utf-8")).hexdigest(),
        },
        "student_records_read": False,
        "student_records_sent": False,
        "raw_model_answer_saved": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use one Gemini Enterprise request.")
    args = parser.parse_args()
    if not args.live:
        parser.error("pass --live to authorize exactly one Gemini Enterprise request")

    evidence = run()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": evidence["status"], "requests": 1,
                      "total_tokens": evidence["gemini"]["total_tokens"],
                      "public_matches": evidence["gemini"]["validated_public_matches"],
                      "evidence": OUTPUT.relative_to(ROOT).as_posix()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
