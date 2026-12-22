"""Compare the same entrypoint; live mode asks two questions through each executor, once."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nutn_agent.web import answer_question, load_data

REQUESTS_PER_ANSWER = 4  # The limit in generation.py: an answer and a check, each retried once at most.
LIVE_BUDGET = 2 * 2 * REQUESTS_PER_ANSWER


def signature(response):
    retrieval = response.get("retrieval") or {}
    return {"status": response["status"], "selected_context": retrieval.get("selected_context"),
            "citations": retrieval.get("citations"), "missing_aspects": retrieval.get("missing_aspects"),
            "fact_coverage": (response.get("generation") or {}).get("fact_coverage")}


def live_pass(response):
    generation = response.get("generation") or {}
    return (response["status"] == "answered" and generation.get("llm_actually_called") is True
            and generation.get("provider_call_state") == "api_call_succeeded"
            and generation.get("citation_validation", {}).get("all_cited_ids_are_selected_evidence") is True
            and not generation.get("unsupported_numeric_claims")
            and generation.get("fact_coverage") == f"{response['retrieval']['total']}/{response['retrieval']['total']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/week06-orchestration-evidence.json")
    args = parser.parse_args()
    fixtures = load_data()[2]["queries"]
    cases = [(case["case_id"], case["query"], "computer-graphics") for case in fixtures]
    cases += [("unsupported", "我還差多少畢業學分？", "computer-graphics"),
              ("second-course", "課程內容是什麼？", "data-structures")]
    offline = []
    for name, question, course in cases:
        results = [answer_question(question, course_id=course, executor=e) for e in ("manual", "langgraph")]
        equal = signature(results[0]) == signature(results[1]) and results[0]["answer"] == results[1]["answer"]
        assert equal, name
        offline.append({"case_id": name, "comparison": "PASS", "results": results})

    failures = []
    for executor in ("manual", "langgraph"):
        for label, error in (("429", type("QuotaError", (Exception,), {"code": 429})("fixture")),
                             ("timeout", TimeoutError("fixture"))):
            models = SimpleNamespace(generate_content=Mock(side_effect=error))
            client = SimpleNamespace(models=models, close=lambda: None)
            with patch("nutn_agent.gemini_gateway.load_setting", return_value="fixture"), patch(
                    "nutn_agent.gemini_gateway.open_client", return_value=client):
                result = answer_question(cases[0][1], "gemini_enterprise", executor=executor)
            # A temporary error is retried once, then the run stops without an answer.
            assert result["status"] == "generation_failed" and models.generate_content.call_count == 2
            assert result["orchestration"]["retries"] == 1
            failures.append({"case_id": label, "test_kind": "injected_provider_failure",
                             "live_status": "LIVE_NOT_RUN", "comparison": "PASS", "result": result})

    live = []
    used = retried = 0
    if args.live:
        # Stop the entire batch on the first failed provider or quality check; never ask again.
        for name, question, course in cases[:2]:
            results = []
            for executor in ("manual", "langgraph"):
                assert used + REQUESTS_PER_ANSWER <= LIVE_BUDGET
                result = answer_question(question, "gemini_enterprise", course, executor)
                used += result["orchestration"]["model_requests"]
                retried += result["orchestration"]["retries"]
                passed = live_pass(result)
                results.append({"live_status": "LIVE_PASS" if passed else "LIVE_FAIL" if result["orchestration"]["model_requests"] else "LIVE_NOT_RUN",
                                "result": result})
                if not passed:
                    break
            equal = len(results) == 2 and all(r["live_status"] == "LIVE_PASS" for r in results) and signature(results[0]["result"]) == signature(results[1]["result"])
            live.append({"case_id": name, "comparison": "PASS" if equal else "FAIL", "results": results})
            if not equal:
                break
    paths = ["nutn_agent/web.py", "nutn_agent/orchestration.py", "nutn_agent/generation.py", "uv.lock"]
    evidence = {"created_at": datetime.now(timezone.utc).isoformat(),
                "tested_base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "tested_uncommitted_files_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths},
                "live_status": "LIVE_NOT_RUN" if not args.live or not used else "LIVE_PASS" if len(live) == 2 and all(r["comparison"] == "PASS" for r in live) else "LIVE_FAIL",
                "model_request_budget": LIVE_BUDGET, "model_requests_used": used, "automatic_retries": retried,
                "offline": offline, "reproducible_failures": failures, "live": live,
                "scope": "Host-directed course read/RAG answer generation; not a Gemini function-calling test",
                "limitations": ["Live natural-language answers may differ; compare evidence and validated facts.",
                                "Fact completion is reported, not hidden; not proof of raw model perfection.",
                                "Latency includes imports/graph compilation; not a calibrated performance benchmark."]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "live_status": evidence["live_status"], "model_requests_used": used}, ensure_ascii=False))
    return 1 if evidence["live_status"] == "LIVE_FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
