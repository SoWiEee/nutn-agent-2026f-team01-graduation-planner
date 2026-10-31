"""Dated report evidence: real ADC Gemini calls, public data and temporary writes."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent import agent, generation, web
from nutn_agent.tool_use import load_tool_host


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    assert not subprocess.check_output(
        ["git", "diff", "HEAD", "--", "nutn_agent", "frontend/src"], cwd=root, text=True
    ), "Commit application changes before recording report evidence."
    calls = 0
    factory = generation._create_agent_platform_client

    class CountedClient:
        def __init__(self):
            self.client = factory(
                generation._load_setting("GOOGLE_CLOUD_PROJECT"),
                generation._load_setting("GOOGLE_CLOUD_LOCATION", generation.DEFAULT_GEMINI_ENTERPRISE_LOCATION),
            )
            self.models = self

        def generate_content(self, **kwargs):
            nonlocal calls
            calls += 1
            return self.client.models.generate_content(**kwargs)

        def close(self):
            self.client.close()

    def summarize_flow(result, expected_tool):
        trace = result.get("trace", {})
        proposals = trace.get("model_proposal", [])
        passed = (result.get("status") == "completed"
                  and trace.get("live_status") == "LIVE_PASS"
                  and trace.get("host_validation") == "passed"
                  and any(item.get("name") == expected_tool for item in proposals)
                  and bool(trace.get("tool_result")) and bool(trace.get("function_response"))
                  and bool(result.get("answer")))
        return {"live_status": "LIVE_PASS" if passed else "LIVE_FAIL",
                "model_proposal": proposals, "host_validation": trace.get("host_validation"),
                "tool_result": trace.get("tool_result"),
                "function_response": trace.get("function_response"),
                "model_summary": trace.get("model_summary"),
                "answer": result.get("answer"),
                "answer_provenance": trace.get("answer_provenance", "model" if passed else None),
                "continuation_count": trace.get("continuation_count", 0),
                "write_outcome": trace.get("write_outcome"),
                "host_verified_status": trace.get("host_verified_status"),
                "stop_reason": trace.get("stop_reason"),
                "error_code": result.get("error", {}).get("code") if isinstance(result.get("error"), dict) else None}

    evidence = {
        "executed_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "application_commit": commit,
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "data_policy": "Public course data and disposable synthetic draft only; no student records or real preferences.",
        "scope": "CLI model-selected function loop; real FastAPI HTTP Q&A. Browser screenshots are indexed separately.",
        "cases": {},
    }
    with tempfile.TemporaryDirectory() as folder:
        host = load_tool_host(root, store_path=Path(folder) / "drafts.json")
        read = agent.run_gemini_flow(
            "請使用 read_course_data 讀取 computer-graphics，根據工具回傳整理課綱主題和來源，不要呼叫寫入工具。",
            host, client_factory=CountedClient)
        evidence["cases"]["model_selected_read"] = summarize_flow(read, "read_course_data")
        print("model-selected read:", evidence["cases"]["model_selected_read"]["live_status"], flush=True)

        arguments = {"request_id": "midterm-synthetic-001", "course_id": "computer-graphics",
                     "semester": "116-1", "plan_note": "合成驗收草稿，不送出選課。"}
        blocked = agent.run_fixture_flow(host, {"name": "save_plan_draft", "arguments": arguments})
        evidence["cases"]["unconfirmed_write"] = {
            "live_status": "LIVE_NOT_RUN", "execution": "DETERMINISTIC_HOST_CHECK",
            "error_code": blocked.get("error", {}).get("code"),
            "write_occurred": (Path(folder) / "drafts.json").exists(),
        }
        write = agent.run_gemini_flow(
            "這是已明確確認、只寫入暫存檔的合成驗收。請使用 save_plan_draft 保存以下原樣參數，然後根據工具結果回答："
            + json.dumps(arguments, ensure_ascii=False), host, confirmed=True, client_factory=CountedClient)
        evidence["cases"]["model_selected_write"] = {
            **summarize_flow(write, "save_plan_draft"),
            "confirmation": "TEST_HARNESS_EXPLICIT_CONFIRMATION; not a browser approval demonstration",
        }
        print("model-selected write:", evidence["cases"]["model_selected_write"]["live_status"], flush=True)
        status = host.call("get_plan_draft_status", {"request_id": arguments["request_id"]})
        replay = host.call("save_plan_draft", arguments, confirmed=True) if status.get("status") == "saved" else {}
        evidence["cases"]["duplicate_write"] = {
            "live_status": "LIVE_NOT_RUN", "execution": "DETERMINISTIC_HOST_CHECK",
            "replayed": replay.get("replayed", False), "status": status.get("status"),
        }
        with patch.object(web, "load_tool_host", return_value=host), \
                patch.object(generation, "_create_agent_platform_client", lambda *_: CountedClient()), \
                TestClient(web.app, base_url="http://127.0.0.1:8765") as client:
            response = client.post("/api/ask", headers={"Origin": "http://127.0.0.1:8765"}, json={
                "question": "計算機圖學是幾學分？", "course_id": "computer-graphics",
                "mode": "gemini_enterprise", "executor": "langgraph",
            })
            result = response.json()
            evidence["cases"]["http_langgraph_qa"] = {
                "live_status": "LIVE_PASS" if response.status_code == 200 and result.get("status") == "answered" else "LIVE_FAIL",
                "http_status": response.status_code, "result": result,
                "tool_selection": "HOST_SELECTED_READ; not a model-selected tool call",
            }
    evidence["sdk_generate_calls"] = calls
    checks = {
        "read_loop": evidence["cases"]["model_selected_read"]["live_status"] == "LIVE_PASS",
        "write_loop": evidence["cases"]["model_selected_write"]["live_status"] == "LIVE_PASS",
        "unconfirmed_no_write": evidence["cases"]["unconfirmed_write"]["error_code"] == "CONFIRMATION_REQUIRED"
        and not evidence["cases"]["unconfirmed_write"]["write_occurred"],
        "duplicate_replayed": evidence["cases"]["duplicate_write"]["replayed"],
        "http_qa": evidence["cases"]["http_langgraph_qa"]["live_status"] == "LIVE_PASS",
    }
    evidence["acceptance"] = checks
    target = root / "artifacts" / "midterm-live-write-fix-2026-10-31.json"
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"acceptance": checks, "sdk_generate_calls": calls}))
    assert all(checks.values()), "See saved evidence; do not relabel failed live cases."


if __name__ == "__main__":
    main()
