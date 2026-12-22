"""The Gemini gateway: only a real True opts in, every block is audited once, and no route opens a client."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from nutn_agent import gemini_gateway, web
from nutn_agent.advisor_chat import AdvisorChat
from nutn_agent.agent_memory import MemoryAgent

BASE = "http://127.0.0.1:8765"
HEADERS = {"Origin": BASE, "Sec-Fetch-Site": "same-origin"}
MISSING = object()
# Routes that log a consent block today, and the one route that never does.
ROUTES = (
    ("/api/ask", {"question": "計算機圖學會學到哪些內容？", "mode": "gemini_enterprise"}, 1),
    ("/api/interest-matches", {"query": "OpenGL 幾何轉換", "mode": "gemini_enterprise"}, 1),
    ("/api/advisor/chat", {"message": "想學圖學與互動設計"}, 1),
    ("/api/agent/memory", {"message": "我喜歡電腦圖學"}, 1),
    ("/api/agent/team", {"message": "我想探索學習興趣"}, 0),
)


class GatewayCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.audit = self.root / "audit.jsonl"
        env = patch.dict(os.environ, {"NUTN_PRIVATE_DIR": str(self.root / "private"),
                                      "NUTN_SAFETY_AUDIT_PATH": str(self.audit),
                                      "GOOGLE_CLOUD_PROJECT": "synthetic-project"})
        env.start()
        self.addCleanup(env.stop)

    def rows(self) -> list[dict]:
        if not self.audit.exists():
            return []
        return [json.loads(line) for line in self.audit.read_text(encoding="utf-8").splitlines()]


class GateTests(GatewayCase):
    def test_only_true_passes_and_anything_else_records_one_block(self):
        self.assertTrue(gemini_gateway.gate(True, "advisor", "想學圖學"))
        self.assertEqual([], self.rows())
        for value in (False, None, "true", 1, MISSING):
            with self.subTest(value=value):
                self.audit.unlink(missing_ok=True)
                self.assertIs(False, gemini_gateway.gate(value, "advisor", "想學圖學"))
                rows = self.rows()
                self.assertEqual(1, len(rows))
                self.assertEqual(("advisor", "blocked", "gemini_consent_required"),
                                 (rows[0]["surface"], rows[0]["decision"], rows[0]["reason_code"]))
                self.assertNotIn("圖學", self.audit.read_text(encoding="utf-8"))

    def test_gate_returns_normally_when_audit_path_is_a_directory(self):
        directory = self.root / "audit-dir"
        directory.mkdir()
        with patch.dict(os.environ, {"NUTN_SAFETY_AUDIT_PATH": str(directory)}):
            self.assertIs(False, gemini_gateway.gate(False, "memory", "x"))
            self.assertTrue(gemini_gateway.gate(True, "memory", "x"))

    def test_settings_are_read_on_every_call(self):
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "first", "GOOGLE_CLOUD_LOCATION": "here",
                                     "GEMINI_MODEL": "model-a", "GEMINI_BACKEND": "cloud"}):
            self.assertEqual(("first", "here", "model-a"), gemini_gateway.settings())
            os.environ["GEMINI_MODEL"] = "model-b"
            self.assertEqual("model-b", gemini_gateway.settings().model)


    def test_api_key_backend_is_opt_in_and_never_exposes_the_key(self):
        environment = {"GEMINI_BACKEND": "api_key", "GEMINI_API_KEY": "synthetic-key", "GEMINI_API_MODEL": "model-c",
                       "GEMINI_THINKING_LEVEL": "low"}
        with patch.dict(os.environ, environment), patch("google.genai.Client") as constructor:
            self.assertNotIn("synthetic-key", str(gemini_gateway.settings()))
            self.assertEqual("model-c", gemini_gateway.settings().model)
            client = gemini_gateway.open_client("api-key", "")
            self.assertEqual("synthetic-key", constructor.call_args.kwargs["api_key"])
            client.models.generate_content(model="model-c", contents="學號 S11159001", config={"response_mime_type": "application/json"})
            sent = constructor.return_value.models.generate_content.call_args.kwargs
            self.assertEqual("LOW", sent["config"].thinking_config.thinking_level.value)
            self.assertNotIn("S11159001", sent["contents"])
        with patch.dict(os.environ, {**environment, "GEMINI_BACKEND": "cloud", "GOOGLE_CLOUD_PROJECT": "first"}), \
                patch("google.genai.Client") as constructor:
            gemini_gateway.open_client(*gemini_gateway.settings()[:2])
            self.assertNotIn("api_key", constructor.call_args.kwargs)


    def test_provider_errors_never_carry_the_key(self):
        from google.genai import errors
        from nutn_agent.agent import run_gemini_flow
        from nutn_agent.tool_use import load_tool_host
        denied = errors.ClientError(403, {"error": {"code": 403, "status": "PERMISSION_DENIED",
                                                    "message": "Consumer 'api_key:synthetic-key' has been suspended."}})
        with patch.dict(os.environ, {"GEMINI_BACKEND": "api_key", "GEMINI_API_KEY": "synthetic-key"}), \
                patch("google.genai.models.Models.generate_content", side_effect=denied):
            result = run_gemini_flow("計算機圖學會學到哪些內容？", load_tool_host(
                Path(web.__file__).resolve().parents[1], store_path=self.root / "drafts.json"))
            self.assertIn("API key", gemini_gateway.access_denied_message())
        self.assertIn("403", result["error"]["detail"])
        self.assertNotIn("synthetic-key", json.dumps(result, ensure_ascii=False, default=str))


class ConsentRouteTests(GatewayCase):
    def post(self, path: str, body: dict, value: object):
        opened = Mock(name="open_client")
        payload = body if value is MISSING else {**body, "gemini_enabled": value}
        with patch("nutn_agent.gemini_gateway.open_client", opened), \
                patch.object(web, "memory_agent", MemoryAgent()), \
                patch.object(web, "advisor_chat", AdvisorChat()), \
                TestClient(app=web.app, base_url=BASE, client=("127.0.0.1", 50140)) as client:
            response = client.post(path, json=payload, headers=HEADERS)
        return response, opened

    def test_no_route_opens_a_client_without_a_real_true(self):
        for path, body, logged in ROUTES:
            for value in (MISSING, False, "true", 1, None):
                with self.subTest(path=path, value=value):
                    self.audit.unlink(missing_ok=True)
                    response, opened = self.post(path, body, value)
                    opened.assert_not_called()
                    rows = self.rows()
                    if type(value) is bool or value is MISSING:
                        self.assertEqual(200, response.status_code, response.text)
                        self.assertEqual(logged, len(rows), rows)
                        self.assertTrue(all(row["reason_code"] == "gemini_consent_required" for row in rows))
                    else:
                        self.assertEqual(400, response.status_code, response.text)
                        self.assertEqual([], rows)
                    audit_text = self.audit.read_text(encoding="utf-8") if self.audit.exists() else ""
                    for text in body.values():
                        self.assertNotIn(text, audit_text)
                    for row in rows:
                        self.assertEqual({"ts", "surface", "decision", "reason_code", "input_sha256"}, set(row))


if __name__ == "__main__":
    unittest.main()
