"""Scoped Agent memory proposals using only synthetic local preferences and Gemini replies."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from nutn_agent.agent_memory import MemoryAgent
from nutn_agent import web
from nutn_agent.preferences import (get_saved_preferences, reset_planning_preferences,
                                   save_planning_preferences, save_preferences)
from nutn_agent.record_manager import RecordConflict
from nutn_agent.web import app


class FakeGemini:
    def __init__(self, *actions):
        self.actions = list(actions)
        self.models = self
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        action = self.actions.pop(0)
        if isinstance(action, Exception):
            raise action
        if isinstance(action, list):
            return SimpleNamespace(function_calls=[SimpleNamespace(name=name, args=args)
                                                   for name, args in action])
        return SimpleNamespace(function_calls=[SimpleNamespace(name=action[0], args=action[1])] if action else [])

    def close(self):
        pass


class AgentMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.storage = Path(self.temp.name) / "private" / "preferences.json"
        self.values = {"entry_year": 112, "interest": "3D 圖學", "max_credits": 18,
                       "term_count": 4, "start_term": "115-1"}

    def agent(self, *actions):
        client = FakeGemini(*actions)
        return MemoryAgent(storage=self.storage, model="fixture-model", client_factory=lambda: client), client

    def test_fresh_read_returns_only_saved_interest_and_never_defaults(self):
        agent, client = self.agent()
        self.assertEqual(agent.read()["interest"], None)
        save_preferences(self.values, expected_version=0, storage=self.storage)
        result = agent.read()
        self.assertEqual((result["action"], result["version"], result["interest"]), ("read", 1, "3D 圖學"))
        self.assertNotIn("entry_year", result)
        self.assertNotIn("max_credits", result)
        self.assertEqual(client.calls, [])
        self.assertEqual(result["memory"], {"type": "interest", "source": "preferences",
                                            "owner": "local_user", "version": 1, "expires_at": None})

    def test_new_interest_is_only_saved_after_approval(self):
        agent, _ = self.agent(("set_saved_interest", {"interest": "我喜歡 3D 圖學相關的課程"}),
                              ("set_saved_interest", {"interest": "我喜歡 3D 圖學相關的課程"}))
        pending = agent.propose("我喜歡 3D 圖學相關的課程")
        self.assertEqual((pending["status"], pending["action"], pending["version"]),
                         ("pending_approval", "update", 0))
        self.assertIsNone(agent.read()["interest"])
        rejected = agent.decide(pending["proposal_id"], approved=False)
        self.assertEqual(rejected["status"], "dismissed")
        self.assertIsNone(agent.read()["interest"])

        pending = agent.propose("我喜歡 3D 圖學相關的課程")
        approved = agent.decide(pending["proposal_id"], approved=True)
        self.assertEqual((approved["version"], agent.read()["interest"]),
                         (1, "我喜歡 3D 圖學相關的課程"))

    def test_withdrawal_waits_for_approval_then_revokes_once(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, client = self.agent(("revoke_saved_interest", {"subject": "3D 圖學"}))

        pending = agent.propose("我對 3D 圖學沒興趣了")
        self.assertEqual((pending["status"], pending["action"], pending["version"]),
                         ("pending_approval", "revoke", 1))
        self.assertEqual(pending["interest"], "3D 圖學")
        self.assertIsNone(pending["candidate_interest"])
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "3D 圖學")
        self.assertEqual(len(client.calls), 1)

        result = agent.decide(pending["proposal_id"], approved=True)
        self.assertEqual((result["status"], result["action"], result["version"], result["interest"]),
                         ("completed", "revoke", 2, None))
        self.assertEqual(agent.read()["interest"], None)
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "")
        self.assertEqual(agent.read()["memory"], {"type": "interest", "source": "agent_confirmed",
                                                    "owner": "local_user", "version": 2, "expires_at": None})
        with self.assertRaises(ValueError):
            agent.decide(pending["proposal_id"], approved=True)

    def test_paraphrased_withdrawal_matches_specific_saved_topic(self):
        saved_interest = "我喜歡 3D 圖學相關的課程"
        save_preferences({**self.values, "interest": saved_interest},
                         expected_version=0, storage=self.storage)
        agent, _ = self.agent(("revoke_saved_interest", {"subject": "3D 圖學的東西"}))
        pending = agent.propose("我現在對 3D 圖學的東西又沒興趣了")
        self.assertEqual((pending["status"], pending["action"], pending["interest"]),
                         ("pending_approval", "revoke", saved_interest))
        self.assertIsNone(pending["candidate_interest"])
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], saved_interest)
        approved = agent.decide(pending["proposal_id"], approved=True)
        self.assertEqual((approved["version"], agent.read()["interest"]), (2, None))

    def test_generic_or_unrelated_revoke_subject_cannot_clear_interest(self):
        save_preferences({**self.values, "interest": "我喜歡 3D 圖學相關的課程"},
                         expected_version=0, storage=self.storage)
        agent, _ = self.agent(("revoke_saved_interest", {"subject": "相關的課程"}),
                              ("revoke_saved_interest", {"subject": "資料分析"}))
        for message in ("我對相關的課程沒興趣了", "我對資料分析沒興趣了"):
            result = agent.propose(message)
            self.assertEqual(result["status"], "needs_clarification")
            self.assertIsNone(result["proposal_id"])
        self.assertEqual(agent.read()["version"], 1)

    def test_correction_preserves_other_preferences_and_identical_repeat_does_not_write(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(("set_saved_interest", {"interest": "資料分析"}),
                              ("set_saved_interest", {"interest": "資料分析"}))
        first = agent.propose("把 3D 圖學改成資料分析")
        self.assertEqual(first["status"], "pending_approval")
        # The run log may show the proposed tool and its field names, never the value.
        self.assertEqual(first["tool_call"], {"name": "set_saved_interest", "fields": ["interest"]})
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "3D 圖學")
        approved = agent.decide(first["proposal_id"], approved=True)
        self.assertEqual((approved["version"], approved["interest"]), (2, "資料分析"))
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["entry_year"], 112)
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["max_credits"], 18)
        repeated = agent.propose("我現在偏好資料分析")
        self.assertEqual(repeated["status"], "needs_clarification")
        self.assertIsNone(repeated["proposal_id"])
        self.assertEqual(agent.read()["version"], 2)

    def test_unknown_or_multiple_model_calls_cannot_create_proposals(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(("unknown_tool", {}),
                              [("set_saved_interest", {"interest": "資料分析"}),
                               ("revoke_saved_interest", {"subject": "3D 圖學"})],
                              ("set_saved_interest", {"interest": "資料分析", "extra": "x"}))
        for _ in range(3):
            result = agent.propose("我現在偏好資料分析")
            self.assertEqual(result["status"], "needs_clarification")
            self.assertIsNone(result["proposal_id"])
        self.assertEqual(agent.read()["version"], 1)

    def test_read_tool_sends_only_interest_context_to_gemini(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, client = self.agent(("read_saved_interest", {}))
        result = agent.propose("請讀取我儲存的興趣")
        self.assertEqual((result["action"], result["interest"]), ("read", "3D 圖學"))
        self.assertIn("3D 圖學", repr(client.calls[0]))
        self.assertNotIn("entry_year", repr(client.calls[0]))
        self.assertNotIn("max_credits", repr(client.calls[0]))

    def test_multiple_interests_update_and_remove_only_target(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(("add_saved_interest", {"value": "資料分析"}),
                              ("update_saved_interest", {"id": "legacy", "value": "電腦圖學"}),
                              ("remove_saved_interest", {"id": "legacy"}))
        added = agent.propose("我也喜歡資料分析")
        self.assertEqual((added["action"], added["candidate_interest"]),
                         ("add", "3D 圖學、資料分析"))
        self.assertEqual(agent.read()["interest"], "3D 圖學")
        saved = agent.decide(added["proposal_id"], approved=True)
        self.assertEqual(saved["interests"], added["candidate_interests"])
        other_id = saved["interests"][1]["id"]
        self.assertEqual([item["value"] for item in saved["interests"]], ["3D 圖學", "資料分析"])
        updated = agent.propose("把 3D 圖學改成電腦圖學", session_id=added["session_id"])
        self.assertEqual(updated["candidate_interest"], "電腦圖學、資料分析")
        agent.decide(updated["proposal_id"], approved=True)
        removed = agent.propose("刪除電腦圖學", session_id=added["session_id"])
        self.assertEqual(removed["candidate_interest"], "資料分析")
        final = agent.decide(removed["proposal_id"], approved=True)
        self.assertEqual([(item["id"], item["value"]) for item in final["interests"]],
                         [(other_id, "資料分析")])
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["entry_year"], 112)

    def test_confirmed_reference_works_but_rejected_context_cannot_mutate(self):
        agent, _ = self.agent(("add_saved_interest", {"value": "資料分析"}),
                              ("update_saved_interest", {"id": "wrong", "value": "資料科學"}),
                              ("update_saved_interest", {"id": "wrong", "value": "資料科學"}),
                              ("remove_saved_interest", {"id": "wrong"}))
        pending = agent.propose("我喜歡資料分析")
        added = agent.decide(pending["proposal_id"], approved=True)
        item_id = added["interests"][0]["id"]
        agent.client_factory().actions[0] = ("update_saved_interest", {"id": item_id, "value": "資料科學"})
        correction = agent.propose("把剛才那個改成資料科學", session_id=pending["session_id"])
        self.assertEqual(correction["status"], "pending_approval")
        agent.decide(correction["proposal_id"], approved=False)
        agent.client_factory().actions[0] = ("update_saved_interest", {"id": item_id, "value": "資料科學"})
        stale = agent.propose("把剛才那個改成資料科學", session_id=pending["session_id"])
        self.assertEqual(stale["status"], "needs_clarification")
        self.assertEqual(agent.read()["interest"], "資料分析")

    def test_unknown_session_and_replayed_old_instruction_are_rejected(self):
        agent, _ = self.agent(("add_saved_interest", {"value": "資料分析"}),
                              ("add_saved_interest", {"value": "資料分析"}))
        pending = agent.propose("我喜歡資料分析")
        agent.decide(pending["proposal_id"], approved=False)
        replay = agent.propose("幫我找課程", session_id=pending["session_id"])
        self.assertEqual(replay["status"], "needs_clarification")
        with self.assertRaises(ValueError):
            agent.propose("我喜歡資料分析", session_id="0" * 32)
        with patch("nutn_agent.agent_memory.monotonic",
                   return_value=agent._sessions[pending["session_id"]]["deadline"] + 1):
            with self.assertRaises(ValueError):
                agent.propose("我喜歡資料分析", session_id=pending["session_id"])
        self.assertIsNone(agent.read()["interest"])

    def test_confirmed_correction_can_be_revoked_by_session_reference(self):
        agent, client = self.agent(("add_saved_interest", {"value": "3D 圖學"}))
        first = agent.propose("我喜歡 3D 圖學")
        agent.decide(first["proposal_id"], approved=True)
        first_id = agent.read()["interests"][0]["id"]
        client.actions.append(("add_saved_interest", {"value": "資料分析"}))
        second = agent.propose("我也喜歡資料分析", session_id=first["session_id"])
        agent.decide(second["proposal_id"], approved=True)
        client.actions.append(("update_saved_interest", {"id": first_id, "value": "互動設計"}))
        corrected = agent.propose("把 3D 圖學改成互動設計", session_id=first["session_id"])
        self.assertEqual(corrected["candidate_interest"], "互動設計、資料分析")
        agent.decide(corrected["proposal_id"], approved=True)
        client.actions.append(("remove_saved_interest", {"id": first_id}))
        removed = agent.propose("撤回剛才更正的那個興趣", session_id=first["session_id"])
        self.assertEqual((removed["status"], removed["target_id"], removed["candidate_interest"]),
                         ("pending_approval", first_id, "資料分析"))
        agent.decide(removed["proposal_id"], approved=True)
        self.assertEqual(agent.read()["interest"], "資料分析")

    def test_course_search_cannot_become_memory_write(self):
        agent, _ = self.agent(("add_saved_interest", {"value": "3D 圖學"}),
                              ("add_saved_interest", {"value": "3D 圖學"}))
        for message in ("我想學 3D 圖學，有哪些課程", "我喜歡 3D 圖學，推薦課程"):
            result = agent.propose(message)
            self.assertIsNone(result["proposal_id"])
        self.assertIsNone(agent.read()["interest"])

    def test_concurrent_approval_consumes_proposal_once(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(("revoke_saved_interest", {"subject": "3D 圖學"}))
        proposal_id = agent.propose("我對 3D 圖學沒興趣了")["proposal_id"]
        def approve():
            try:
                return agent.decide(proposal_id, approved=True)["status"]
            except ValueError:
                return "replayed"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: approve(), range(2)))
        self.assertCountEqual(results, ["completed", "replayed"])
        self.assertEqual(agent.read()["version"], 2)

    def test_dismiss_expiry_and_stale_version_leave_storage_unchanged(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(*[("revoke_saved_interest", {"subject": "3D 圖學"})] * 3)
        dismissed = agent.propose("我對 3D 圖學沒興趣了")
        self.assertEqual(agent.decide(dismissed["proposal_id"], approved=False)["status"], "dismissed")
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "3D 圖學")

        with patch("nutn_agent.agent_memory.monotonic", return_value=100):
            expired = agent.propose("我對 3D 圖學沒興趣了")
        with patch("nutn_agent.agent_memory.monotonic", return_value=401):
            with self.assertRaises(ValueError):
                agent.decide(expired["proposal_id"], approved=True)
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "3D 圖學")

        stale = agent.propose("我對 3D 圖學沒興趣了")
        save_preferences({**self.values, "interest": "資料分析"}, expected_version=1, storage=self.storage)
        with self.assertRaises(RecordConflict):
            agent.decide(stale["proposal_id"], approved=True)
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "資料分析")

    def test_refusal_ambiguity_and_provider_failure_do_not_create_proposals(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(("revoke_saved_interest", {"subject": "3D 圖學"}),
                              ("set_saved_interest", {"interest": "資料分析"}),
                              ("set_saved_interest", {"interest": "資料分析"}),
                              RuntimeError("synthetic provider failure"))
        refusal = agent.propose("我不想刪除 3D 圖學的興趣")
        ambiguous = agent.propose("也許我對資料分析有興趣？")
        refused_save = agent.propose("我不要儲存資料分析")
        failure = agent.propose("我現在偏好資料分析")
        self.assertEqual((refusal["status"], ambiguous["status"], refused_save["status"], failure["status"]),
                         ("declined", "needs_clarification", "declined", "failed"))
        self.assertTrue(all(item["proposal_id"] is None for item in (refusal, ambiguous, refused_save, failure)))
        prefs = get_saved_preferences(storage=self.storage)
        assert prefs is not None
        self.assertEqual(prefs["interest"], "3D 圖學")

    def test_http_private_guard_and_approval_flow(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        agent, _ = self.agent(("revoke_saved_interest", {"subject": "3D 圖學"}))
        base = "http://127.0.0.1:8765"
        headers = {"Origin": base, "Sec-Fetch-Site": "same-origin"}
        with patch("nutn_agent.web.memory_agent", agent):
            with TestClient(app, base_url=base, client=("127.0.0.1", 50100)) as client:
                self.assertEqual(client.get("/api/agent/memory", headers=headers).json()["interest"], "3D 圖學")
                pending = client.post("/api/agent/memory", json={"message": "我對 3D 圖學沒興趣了",
                                                                 "gemini_enabled": True}, headers=headers)
                self.assertEqual(pending.status_code, 200)
                self.assertRegex(pending.json()["session_id"], r"^[0-9a-f]{32}$")
                proposal_id = pending.json()["proposal_id"]
                prefs = get_saved_preferences(storage=self.storage)
                assert prefs is not None
                self.assertEqual(prefs["interest"], "3D 圖學")
                approved = client.post("/api/agent/memory/decide", json={"proposal_id": proposal_id, "approved": True}, headers=headers)
                self.assertEqual((approved.status_code, approved.json()["interest"]), (200, None))
                invalid = client.post("/api/agent/memory/decide", json={"proposal_id": proposal_id, "approved": 1}, headers=headers)
                self.assertEqual(invalid.status_code, 400)
            with TestClient(app, base_url=base, client=("203.0.113.1", 50000)) as remote:
                denied = remote.get("/api/agent/memory", headers=headers)
                self.assertEqual(denied.status_code, 403)
                self.assertEqual(remote.post("/api/agent/memory", json={"message": "請讀取偏好"}, headers=headers).status_code, 403)
                self.assertEqual(remote.post("/api/agent/memory/decide", json={"proposal_id": proposal_id, "approved": True}, headers=headers).status_code, 403)

    def test_http_planning_preferences_cannot_write_or_clear_agent_memory(self):
        save_preferences(self.values, expected_version=0, storage=self.storage)
        base = "http://127.0.0.1:8765"
        headers = {"Origin": base, "Sec-Fetch-Site": "same-origin"}
        with patch.object(web.preferences, "save_planning_preferences",
                          side_effect=lambda values, *, expected_version:
                          save_planning_preferences(values, expected_version=expected_version,
                                                    storage=self.storage)), \
                patch.object(web.preferences, "reset_planning_preferences",
                             side_effect=lambda *, expected_version:
                             reset_planning_preferences(expected_version=expected_version,
                                                        storage=self.storage)):
            with TestClient(app, base_url=base, client=("127.0.0.1", 50101)) as client:
                denied = client.put("/api/preferences", json={
                    "values": {"entry_year": 113, "interest": "未核准覆寫", "max_credits": 18,
                               "term_count": 4, "start_term": "115-1"},
                    "expected_version": 1,
                }, headers=headers)
                self.assertEqual(denied.status_code, 400)

                saved = client.put("/api/preferences", json={
                    "values": {"entry_year": 113, "max_credits": 15,
                               "term_count": 5, "start_term": "115-2"},
                    "expected_version": 1,
                }, headers=headers)
                self.assertEqual((saved.status_code, saved.json()["interest"]), (200, "3D 圖學"))
                reset = client.request("DELETE", "/api/preferences", json={"expected_version": 2},
                                       headers=headers)
                self.assertEqual((reset.status_code, reset.json()["interest"]), (200, "3D 圖學"))
                self.assertEqual((reset.json()["max_credits"], reset.json()["term_count"],
                                  reset.json()["start_term"]), (18, 4, None))


if __name__ == "__main__":
    unittest.main()
