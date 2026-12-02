"""Dated report evidence: real ADC Gemini calls, public data and temporary writes."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent import agent, generation, web
from nutn_agent.agent_memory import MemoryAgent
from nutn_agent.tool_use import load_tool_host


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=root / "artifacts/midterm-live-write-fix-2026-10-31.json")
    parser.add_argument("--allow-dirty", action="store_true", help="Record working-tree source hashes instead of claiming a clean commit")
    args = parser.parse_args()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    source_diff = subprocess.check_output(
        ["git", "diff", "HEAD", "--", "nutn_agent", "frontend/src"], cwd=root, text=True
    )
    assert not source_diff or args.allow_dirty, "Commit application changes before recording report evidence, or use --allow-dirty with source hashes."
    source_hashes = {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in sorted((root / "nutn_agent").rglob("*.py"))}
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

    evidence: dict[str, Any] = {
        "executed_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "application_commit": commit,
        "application_source_committed": not bool(source_diff),
        "source_diff_sha256": hashlib.sha256(source_diff.encode()).hexdigest(),
        "source_files_sha256": source_hashes,
        "model": generation._load_setting("GEMINI_MODEL", generation.DEFAULT_GEMINI_MODEL),
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "data_policy": "Public course data and disposable synthetic draft only; no student records or real preferences.",
        "scope": "CLI model-selected function loop; real FastAPI HTTP Q&A. Browser screenshots are indexed separately.",
        "cases": {},
    }

    def checkpoint():
        evidence["sdk_generate_calls"] = calls
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with tempfile.TemporaryDirectory() as folder:
        host = load_tool_host(root, store_path=Path(folder) / "drafts.json")
        read = agent.run_gemini_flow(
            "請使用 read_course_data 讀取 computer-graphics，根據工具回傳整理課綱主題和來源，不要呼叫寫入工具。",
            host, client_factory=CountedClient)
        evidence["cases"]["model_selected_read"] = summarize_flow(read, "read_course_data")
        print("model-selected read:", evidence["cases"]["model_selected_read"]["live_status"], flush=True)
        checkpoint()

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
        checkpoint()
        status = host.call("get_plan_draft_status", {"request_id": arguments["request_id"]})
        replay = host.call("save_plan_draft", arguments, confirmed=True) if status.get("status") == "saved" else {}
        evidence["cases"]["duplicate_write"] = {
            "live_status": "LIVE_NOT_RUN", "execution": "DETERMINISTIC_HOST_CHECK",
            "replayed": replay.get("replayed", False), "status": status.get("status"),
        }
        with patch.object(web, "load_tool_host", return_value=host), \
                patch.object(generation, "_create_agent_platform_client", lambda *_: CountedClient()), \
                TestClient(web.app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50100)) as client:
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
            checkpoint()
            memory = MemoryAgent(storage=Path(folder) / "preferences.json", client_factory=CountedClient)
            headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}
            with patch.object(web, "memory_agent", memory):
                def memory_case(name, message, approved, expected_action):
                    before_response = client.get("/api/agent/memory", headers=headers)
                    if before_response.status_code != 200:
                        evidence["cases"][name] = {"live_status": "LIVE_NOT_RUN",
                            "reason": "HTTP precondition failed before this model call",
                            "http_status": before_response.status_code}
                        checkpoint()
                        before_response.raise_for_status()
                    before = before_response.json()
                    response = client.post("/api/agent/memory", headers=headers, json={
                        "message": message, "expected_version": before["version"],
                    })
                    proposal = response.json()
                    unchanged = client.get("/api/agent/memory", headers=headers).json() == before
                    decision = None
                    if proposal.get("status") == "pending_approval":
                        response = client.post("/api/agent/memory/decide", headers=headers, json={
                            "proposal_id": proposal["proposal_id"], "approved": approved,
                        })
                        decision = {"http_status": response.status_code, "result": response.json()}
                    after = client.get("/api/agent/memory", headers=headers).json()
                    reloaded = MemoryAgent(storage=memory.storage).read()
                    passed = (unchanged and proposal.get("action") == expected_action
                              and decision is not None and decision["http_status"] == 200
                              and after == reloaded
                              and (after["version"] > before["version"] if approved else after == before))
                    evidence["cases"][name] = {
                        "live_status": "LIVE_PASS" if passed else "LIVE_FAIL",
                        "execution": "Real Gemini proposal; actual HTTP approval and temporary file; harness clicks, not browser UI",
                        "proposal": proposal, "decision": decision, "before": before, "after": after,
                        "no_write_before_approval": unchanged, "fresh_instance_readback": after == reloaded,
                    }
                    print(name + ": " + evidence["cases"][name]["live_status"], flush=True)
                    checkpoint()
                    return after

                memory_case("http_memory_rejection", "請記住我喜歡資訊安全", False, "add")
                saved = memory_case("http_memory_approval", "請記住我喜歡互動設計", True, "add")
                response = client.post("/api/agent/memory", headers=headers, json={"message": "請讀取已保存的興趣偏好"})
                recalled = response.json()
                evidence["cases"]["http_memory_new_session_read"] = {
                    "live_status": "LIVE_PASS" if response.status_code == 200
                    and recalled.get("action") == "read"
                    and recalled.get("interests") == saved.get("interests")
                    and bool(saved.get("interests")) else "LIVE_FAIL",
                    "execution": "Real Gemini read intent in a new short-term session; same temporary preference file",
                    "result": recalled,
                }
                updated = memory_case("http_memory_update", "請把互動設計這項興趣改成聲音設計", True, "update")
                target_interest = next((topic for topic in ("聲音設計", "互動設計")
                                        if any(topic in item["value"] for item in updated.get("interests", []))), None)
                if target_interest:
                    memory_case("http_memory_withdrawal", f"請刪除{target_interest}這項興趣", True, "revoke")
                else:
                    evidence["cases"]["http_memory_withdrawal"] = {
                        "live_status": "LIVE_NOT_RUN", "reason": "Required saved interest was not created; no fabricated continuation",
                    }
    evidence["sdk_generate_calls"] = calls
    checks = {
        "read_loop": evidence["cases"]["model_selected_read"]["live_status"] == "LIVE_PASS",
        "write_loop": evidence["cases"]["model_selected_write"]["live_status"] == "LIVE_PASS",
        "unconfirmed_no_write": evidence["cases"]["unconfirmed_write"]["error_code"] == "CONFIRMATION_REQUIRED"
        and not evidence["cases"]["unconfirmed_write"]["write_occurred"],
        "duplicate_replayed": evidence["cases"]["duplicate_write"]["replayed"],
        "http_qa": evidence["cases"]["http_langgraph_qa"]["live_status"] == "LIVE_PASS",
        "memory_rejection": evidence["cases"]["http_memory_rejection"]["live_status"] == "LIVE_PASS",
        "memory_approval": evidence["cases"]["http_memory_approval"]["live_status"] == "LIVE_PASS",
        "memory_new_session_read": evidence["cases"]["http_memory_new_session_read"]["live_status"] == "LIVE_PASS",
        "memory_update": evidence["cases"]["http_memory_update"]["live_status"] == "LIVE_PASS",
        "memory_withdrawal": evidence["cases"]["http_memory_withdrawal"]["live_status"] == "LIVE_PASS",
    }
    evidence["acceptance"] = checks
    assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
               for name, digest in source_hashes.items()), "Source changed during verification"
    target = args.output
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"acceptance": checks, "sdk_generate_calls": calls}))
    assert all(checks.values()), "See saved evidence; do not relabel failed live cases."


if __name__ == "__main__":
    main()
