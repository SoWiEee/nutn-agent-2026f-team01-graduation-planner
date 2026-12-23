"""One owner for the private-data location; NUTN_PRIVATE_DIR redirects it at call time."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nutn_agent import safety_audit, web
from nutn_agent.plan_store import PlanStore
from nutn_agent.preferences import save_preferences
from nutn_agent.private_storage import PrivateSizeError, atomic_json, locked, private_path, private_root, read_json
from nutn_agent.study_tasks import StudyTaskStore
from nutn_agent.tool_use import draft_path, load_tool_host

ROOT = Path(__file__).resolve().parents[1]
PREFS = {"entry_year": 112, "interest": "3D 圖學", "max_credits": 18, "term_count": 4, "start_term": None}


def env(value=None):
    """Patch NUTN_PRIVATE_DIR (None removes it); restored on exit."""
    patcher = patch.dict(os.environ)
    patcher.start()
    os.environ.pop("NUTN_PRIVATE_DIR", None)
    if value is not None:
        os.environ["NUTN_PRIVATE_DIR"] = str(value)
    return patcher


class PrivateRootTests(unittest.TestCase):
    def use(self, value=None):
        self.addCleanup(env(value).stop)

    def temp(self) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name)

    def test_unset_and_empty_use_repo_local_private(self):
        for value in (None, ""):
            with self.subTest(value=value):
                self.use(value)
                self.assertEqual(ROOT / ".local" / "private", private_root())

    def test_relative_is_rejected(self):
        self.use("relative/private")
        with self.assertRaises(ValueError) as caught:
            private_root()
        self.assertNotIn("relative", str(caught.exception))

    def test_inside_repo_outside_local_is_rejected(self):
        for inside in (ROOT / "frontend" / "dist", ROOT / "docs", ROOT, ROOT / ".local" / ".." / "docs"):
            with self.subTest(inside=inside):
                self.use(inside)
                with self.assertRaises(ValueError) as caught:
                    private_root()
                self.assertNotIn(str(ROOT), str(caught.exception))

    def test_outside_repo_and_under_local_are_accepted(self):
        outside = self.temp()
        for value in (outside, ROOT / ".local" / "x"):
            with self.subTest(value=value):
                self.use(value)
                self.assertEqual(value, private_root())
                self.assertEqual(value / "preferences.json", private_path("preferences.json"))

    def test_bad_names_are_rejected(self):
        self.use(None)
        for name in ("", ".", "..", "a/b", "a\\b" if os.name == "nt" else "../a"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                private_path(name)

    def test_env_set_after_web_import_redirects_writes(self):
        root = self.temp() / "private"
        self.use(root)
        os.environ.pop("NUTN_SAFETY_AUDIT_PATH", None)
        save_preferences(PREFS, expected_version=0)
        self.assertEqual("3D 圖學", json.loads((root / "preferences.json").read_text("utf-8"))
                         ["preferences"]["interest"])
        self.assertEqual("3D 圖學", web.memory_agent.read()["interest"])
        PlanStore()._write([])
        self.assertTrue((root / "semester_plans.json").is_file())
        safety_audit.record("test", "allowed", "redirect_check", "x")
        self.assertIn("redirect_check", (root / "safety-audit.jsonl").read_text("utf-8"))

    def test_plan_drafts_follow_the_redirect_and_otherwise_keep_their_old_place(self):
        root = self.temp() / "private"
        self.use(root)
        self.assertEqual(root / "plan_drafts.json", load_tool_host().store_path)
        self.use(None)
        self.assertEqual(ROOT / ".local" / "plan_drafts.json", draft_path())

    def test_symlinked_private_root_still_refused(self):
        base = self.temp()
        (base / "real").mkdir()
        link = base / "link"
        try:
            os.symlink(base / "real", link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Creating symlinks is not permitted here.")
        self.use(link)
        self.assertEqual(link, private_root())
        with self.assertRaisesRegex(ValueError, "私有規劃資料位置無效"):
            PlanStore()._write([])
        with self.assertRaisesRegex(ValueError, "cannot be a symlink"):
            save_preferences(PREFS, expected_version=0)
        self.assertEqual([], list((base / "real").iterdir()))


HOLD = """
import sys, time
from pathlib import Path
from nutn_agent.private_storage import locked
storage = Path(sys.argv[1])
with locked(storage):
    print("held", flush=True)
    time.sleep(0.6)
    storage.with_name("released").touch()
"""


class PrivateFileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "private" / "data.json"

    def test_a_missing_file_reads_as_none_and_a_write_round_trips(self):
        self.assertIsNone(read_json(self.path))
        atomic_json(self.path, {"版本": 1})
        self.assertEqual({"版本": 1}, read_json(self.path))
        self.assertEqual(["data.json"], [item.name for item in self.path.parent.iterdir()])

    def test_a_file_holding_null_is_refused_like_any_other_damaged_file(self):
        self.path.parent.mkdir()
        self.path.write_text("null", encoding="utf-8")
        for read in (lambda: read_json(self.path), lambda: PlanStore(self.path).list({}),
                     lambda: StudyTaskStore(self.path).list()):
            with self.assertRaises(ValueError):
                read()
        self.assertEqual("null", self.path.read_text("utf-8"))

    def test_a_refused_write_keeps_the_old_file(self):
        atomic_json(self.path, {"a": 1})
        with self.assertRaises(PrivateSizeError):
            atomic_json(self.path, {"a": "x" * 50}, limit=20)
        with self.assertRaises(FileExistsError):
            atomic_json(self.path, {"a": 2}, replace=False)
        with self.assertRaises(PrivateSizeError):
            read_json(self.path, limit=3)
        self.assertEqual({"a": 1}, read_json(self.path))
        self.assertEqual(["data.json"], [item.name for item in self.path.parent.iterdir()])

    def test_plans_and_tasks_wait_for_another_process(self):
        for store in (lambda: PlanStore(self.path).list({}), lambda: StudyTaskStore(self.path).list()):
            released = self.path.with_name("released")
            released.unlink(missing_ok=True)
            other = subprocess.Popen([sys.executable, "-c", HOLD, str(self.path)], cwd=ROOT,
                                     stdout=subprocess.PIPE, text=True)
            try:
                assert other.stdout is not None
                self.assertEqual("held", other.stdout.readline().strip())
                self.assertEqual([], store())
                self.assertTrue(released.exists())
                with locked(self.path):
                    pass
            finally:
                other.communicate(timeout=10)


if __name__ == "__main__":
    unittest.main()
