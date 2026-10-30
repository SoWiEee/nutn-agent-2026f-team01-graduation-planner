"""Live Gemini acceptance with synthetic interests and temporary storage only."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from nutn_agent import agent_memory, course_recommendation, generation, web


def main() -> None:
    calls = 0
    factory = generation._create_agent_platform_client

    class CountedClient:
        def __init__(self, project, location):
            self.client = factory(project, location)
            self.models = self

        def generate_content(self, **kwargs):
            nonlocal calls
            calls += 1
            return self.client.models.generate_content(**kwargs)

        def close(self):
            self.client.close()

    evidence = {"synthetic_only": True, "private_records_accessed": False,
                "real_saved_preferences_used": False, "checks": {}}
    with tempfile.TemporaryDirectory() as folder, \
            patch.object(agent_memory, "_create_agent_platform_client", CountedClient), \
            patch.object(course_recommendation, "_create_agent_platform_client", CountedClient), \
            patch.object(generation, "_create_agent_platform_client", CountedClient):
        memory = agent_memory.MemoryAgent(storage=Path(folder) / "preferences.json")
        session = None

        def proposal(message, action):
            nonlocal session
            before = memory.read()
            result = memory.propose(message, session_id=session)
            session = result.get("session_id")
            assert result["status"] == "pending_approval", (action, result["status"])
            assert result["action"] == action, (action, result["action"])
            assert memory.read() == before, "proposal wrote before approval"
            return result

        first = proposal("我喜歡3D圖學", "add")
        memory.decide(first["proposal_id"], approved=True)
        second = proposal("另外我也喜歡資料分析", "add")
        memory.decide(second["proposal_id"], approved=True)
        assert len(memory.read()["interests"]) == 2
        evidence["checks"]["add_preserves_existing"] = True
        updated = proposal("把3D圖學改成互動設計", "update")
        memory.decide(updated["proposal_id"], approved=True)
        assert len(memory.read()["interests"]) == 2
        withdrawn = proposal("請撤回剛才更正的那個興趣", "revoke")
        memory.decide(withdrawn["proposal_id"], approved=True)
        assert len(memory.read()["interests"]) == 1
        assert "資料分析" in memory.read()["interest"]
        evidence["checks"]["contextual_update_and_partial_withdrawal"] = True
        rejected = proposal("另外我也喜歡資訊安全", "add")
        before = memory.read()
        memory.decide(rejected["proposal_id"], approved=False)
        assert memory.read() == before
        evidence["checks"]["rejection_does_not_write"] = True
        fresh = memory.propose("請撤回剛才更正的那個興趣")
        assert fresh["status"] != "pending_approval"
        evidence["checks"]["new_session_does_not_reuse_old_referent"] = True
        print("synthetic multi-interest memory checks passed", flush=True)

        ranked = course_recommendation.interest_matches(
            "我想做能用滑鼠旋轉的立體場景，找相關課程", "gemini_enterprise")
        assert ranked.get("ranking_status") in {"verified", "fallback_lexical"}
        assert ranked.get("semantic_rewrite", {}).get("status") == "validated"
        assert ranked["matches"], "semantic query returned no supported courses"
        if ranked["ranking_status"] == "fallback_lexical":
            assert all("explanation" not in item for item in ranked["matches"])
        evidence["checks"]["bounded_rewrite_and_safe_ranking"] = True
        evidence["ranking"] = {"course_ids": [item["course_id"] for item in ranked["matches"]],
                               "status": ranked["ranking_status"],
                               "verification": ranked.get("semantic_verification")}
        print("bounded rewrite and safe ranking checks passed", flush=True)
        answer = web.answer_question("計算機圖學的課綱主題和期末專題成果是什麼？",
                                     mode="gemini_enterprise")
        assert answer["status"] in {"answered", "generation_failed"}, answer.get("reason")
        if answer["status"] == "answered":
            assert answer["generation"]["semantic_verification"]["status"] == "supported"
        else:
            assert answer["answer"] is None
        evidence["checks"]["answer_semantic_gate"] = True
        evidence["answer_status"] = answer["status"]
        evidence["answer_completion"] = answer["generation"].get("answer_completion")
        simple = web.answer_question("計算機圖學是幾學分？", mode="gemini_enterprise")
        assert simple["status"] == "answered", simple.get("reason")
        assert simple["generation"]["semantic_verification"]["status"] == "supported"
        evidence["checks"]["simple_supported_answer"] = True
        colloquial = web.answer_question("這堂最後會交出什麼東西", mode="gemini_enterprise")
        assert colloquial["status"] in {"answered", "insufficient_evidence", "generation_failed"}, colloquial.get("reason")
        assert colloquial["retrieval"]["semantic_rewrite"]["aspects"]
        assert 1 <= colloquial["orchestration"]["model_requests"] <= 3
        if colloquial["status"] == "answered":
            assert colloquial["generation"]["semantic_verification"]["status"] == "supported"
        else:
            assert colloquial["answer"] is None
        evidence["checks"]["colloquial_question_rewrite"] = True
        evidence["colloquial_status"] = colloquial["status"]
        evidence["colloquial_missing_aspects"] = colloquial["retrieval"].get("missing_aspects", [])
    evidence["sdk_generate_calls"] = calls
    target = Path("artifacts/agent-improvements-live.json")
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "sdk_generate_calls": calls, "checks": evidence["checks"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
