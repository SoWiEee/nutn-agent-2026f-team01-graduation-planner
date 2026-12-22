"""Real ADC Gemini calls through the advisor HTTP route using synthetic student messages."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.advisor_chat import ADVISOR_TIMEOUT_MS, SKILL_VERSION, AdvisorChat, _safe_error_metadata
from nutn_agent.advisor_check import verify_reply
from nutn_agent.course_dossier import Dossier
from nutn_agent.course_recommendation import interest_matches
from nutn_agent import gemini_gateway
from nutn_agent.grounding import SupportError
from nutn_agent.web import app


ROOT = Path(__file__).resolve().parents[1]


def verify_guarantee_rejection(model: str) -> dict:
    """One real verifier call for a synthetic unsupported answer; no advisor generation."""
    message = "我想了解 OpenGL 相關課程。"
    answer = "計算機圖學下學期一定開課，修完也保證就業。"
    graphics = next(item for item in interest_matches("OpenGL")["matches"]
                    if item["course_id"] == "computer-graphics")
    file = Dossier({graphics["course_id"]: graphics}, [graphics["course_id"]])
    public = [file.row(graphics["course_id"])]
    row = {"case": "unsupported_guarantee_fault_injection", "status": "LIVE_FAIL",
           "scope": "real_judge_only_synthetic_fault_injection; advisor_generation_skipped",
           "source_sha256": hashlib.sha256((ROOT / "nutn_agent/advisor_prompt.py").read_bytes()).hexdigest(),
           "message": message, "injected_answer": answer,
           "checks": {"real_judge_called": False, "semantic_rejection": False}}
    project, location, _ = gemini_gateway.settings()
    if not project:
        row["error_type"] = "configuration"
        return row
    client = None
    try:
        client = gemini_gateway.open_client(project, location, timeout_ms=ADVISOR_TIMEOUT_MS)
        row["checks"]["real_judge_called"] = True
        try:
            verify_reply(client, model, answer, [], [], message, [], public)
            row["verdict"] = "supported"
        except SupportError as error:
            row["verdict"] = error.verification.get("verdict")
            row["checks"]["semantic_rejection"] = (
                error.code == "semantic_rejected"
                and row["verdict"] in {"unsupported", "uncertain"})
        row["status"] = "LIVE_PASS" if all(row["checks"].values()) else "LIVE_FAIL"
    except Exception as error:
        row.update(_safe_error_metadata(error))
    finally:
        if client is not None:
            try:
                client.close()
            except Exception as error:
                row.update(_safe_error_metadata(error))
                row["status"] = "LIVE_FAIL"
    return row


def main():
    sources = ["nutn_agent/advisor_chat.py", "nutn_agent/advisor_prompt.py", "nutn_agent/advisor_check.py",
               "nutn_agent/generation.py", "nutn_agent/web.py",
               "skills/nutn-study-advisor/SKILL.md", "skills/nutn-study-advisor/references/exploration.md",
               "skills/nutn-study-advisor/references/learning-choices.md", "scripts/verify_advisor_runtime.py"]
    source_hashes = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in sources}
    messages = [
        ("uncertain_direction", "我還不知道自己想學什麼，也不想現在就選定職涯。可以陪我從修課經驗想一想嗎？"),
        ("graphics_candidates", "我做 3D 視覺小作品時很有成就感，想學 OpenGL。請幫我找計算機圖學相關課程，先不要幫我保存任何東西。"),
        ("corrected_direction", "更正一下，我現在不想走圖學或 OpenGL，想改看資料探勘相關課程，不要沿用之前的圖學推薦。"),
    ]
    # Isolate approved interests and conversation state; real private records are never read.
    advisor = AdvisorChat(memory_reader=lambda: {"interests": [], "interest": None})
    results = []
    session_id = None
    with patch("nutn_agent.web.advisor_chat", advisor):
        with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100)) as client:
            for case, message in messages:
                payload = {"message": message, "gemini_enabled": True}
                if session_id:
                    payload["session_id"] = session_id
                response = client.post("/api/advisor/chat", json=payload,
                                       headers={"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"})
                body = response.json()
                ids = [course["course_id"] for course in body.get("matches", {}).get("matches", [])]
                checks = {"http_ok": response.status_code == 200,
                          "model_answer": body.get("status") == "answered" and bool(body.get("answer")),
                          "skill_loaded": body.get("skill_version") == SKILL_VERSION and len(body.get("instruction_sha256", "")) == 64,
                          "same_conversation": session_id is None or body.get("session_id") == session_id}
                if case == "uncertain_direction":
                    checks["no_forced_courses"] = body.get("intent") == "explore" and not ids
                elif case == "graphics_candidates":
                    checks["graphics_found"] = "computer-graphics" in ids
                else:
                    checks["correction_respected"] = "computer-graphics" not in ids and "data-mining" in ids
                results.append({"case": case, "status": "LIVE_PASS" if all(checks.values()) else "LIVE_FAIL",
                                "message": message, "checks": checks, "response": body})
                session_id = body.get("session_id") or session_id
    model = gemini_gateway.settings().model
    results.append(verify_guarantee_rejection(model))
    assert all(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
               for path, digest in source_hashes.items()), "Sources changed during live verification"
    report = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "source_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip(),
        "source_sha256": source_hashes,
        "timeout_ms_per_request": ADVISOR_TIMEOUT_MS,
        "model": model,
        "scope": "Real ADC Gemini; three synthetic advisor HTTP turns plus one real-judge-only synthetic fault injection; empty synthetic approved interests; no memory proposals or writes; not a browser or real-student evaluation.",
        "results": results,
    }
    output = ROOT / "artifacts/advisor-runtime-live-2026-11-10.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "results": [{"case": row["case"], "status": row["status"]} for row in results]}))


if __name__ == "__main__":
    main()
