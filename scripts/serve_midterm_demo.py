"""Disposable local demo state; real application, public catalog and real Gemini."""
from __future__ import annotations

import tempfile
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from unittest.mock import patch

import uvicorn

from nutn_agent import preferences, student_records, web
from nutn_agent.agent_memory import MemoryAgent
from nutn_agent.plan_store import PlanStore
from nutn_agent.tool_use import load_tool_host


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="nutn-midterm-demo-") as folder, ExitStack() as stack:
        private = Path(folder)
        pref_file = private / "preferences.json"
        stack.enter_context(patch.object(web, "memory_agent", MemoryAgent(storage=pref_file)))
        stack.enter_context(patch.object(web, "PlanStore", partial(PlanStore, storage=private / "plans.json")))
        stack.enter_context(patch.object(web, "load_tool_host", partial(load_tool_host, store_path=private / "drafts.json")))
        stack.enter_context(patch.object(web, "student_records_payload", partial(
            student_records.student_records_payload, storage=private / "istu.json",
            normalized_storage=private / "student_records.json")))
        stack.enter_context(patch.object(web, "sources_payload", partial(
            student_records.sources_payload, storage=private / "student_records.json")))
        for name in ("get_preferences", "get_saved_preferences", "save_planning_preferences", "reset_planning_preferences"):
            stack.enter_context(patch.object(preferences, name, partial(getattr(preferences, name), storage=pref_file)))
        print("Disposable demo: empty student records, preferences and plans; real Gemini remains enabled.", flush=True)
        uvicorn.run(web.app, host="127.0.0.1", port=8767)


if __name__ == "__main__":
    main()
