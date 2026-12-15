"""Local, explicitly confirmed learning tasks; no model or student-record access."""

from __future__ import annotations

import builtins
import json
import os
import tempfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import cast
from uuid import UUID, uuid4

from .private_storage import private_path
from .student_records import _json_bytes, _read_limited, _text
from .tool_use import COURSE_IDS
from .semester_planner import validate_priority_policy


MAX_TASKS = 30
MAX_BYTES = 131_072
_LOCK = RLock()


class TaskConflict(ValueError):
    pass


class TaskNotFound(LookupError):
    pass


def _id(value: object) -> str:
    if type(value) is not str:
        raise ValueError("任務 id 格式無效。")
    try:
        if str(UUID(value)) != value:
            raise ValueError
    except ValueError as exc:
        raise ValueError("任務 id 格式無效。") from exc
    return value


def _text_field(value: object, field: str, limit: int) -> str:
    if type(value) is not str or not _text(value.replace("\n", " "), limit):
        raise ValueError(f"{field} 須為 1 至 {limit} 個字且不含控制字元。")
    return value.strip()


def _course_ids(value: object) -> list[str]:
    if (type(value) is not list or len(value) > len(COURSE_IDS)
            or any(type(item) is not str or item not in COURSE_IDS for item in value)
            or len(set(value)) != len(value)):
        raise ValueError("selected_course_ids 須為不重複的公開課程 ID。")
    return cast(list[str], value)


def _revision(value: object) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("expected_revision 格式無效。")
    return value


class StudyTaskStore:
    def __init__(self, storage: Path | None = None):
        self._storage = None if storage is None else Path(storage)

    @property
    def storage(self) -> Path:
        return private_path("study_tasks.json") if self._storage is None else self._storage

    def _safe_path(self) -> None:
        if any(part.is_symlink() for part in (self.storage, *self.storage.parents)):
            raise ValueError("私有任務資料位置無效。")

    def _read(self) -> builtins.list[dict]:
        self._safe_path()
        if not self.storage.exists():
            return []
        try:
            data = _json_bytes(_read_limited(self.storage))
            if not isinstance(data, dict) or set(data) != {"version", "tasks"} or data["version"] != 1:
                raise ValueError
            tasks = data["tasks"]
            if type(tasks) is not list or len(tasks) > MAX_TASKS:
                raise ValueError
            required = {"id", "kind", "title", "goal", "selected_course_ids", "proposed_priority",
                        "confirmed_priority", "confirmed_at", "actions", "review", "revision",
                        "created_at", "updated_at"}
            if any(type(item) is not dict or set(item) != required for item in tasks):
                raise ValueError
            if len({_id(item["id"]) for item in tasks}) != len(tasks):
                raise ValueError
            for item in tasks:
                if type(item["kind"]) is not str or item["kind"] not in {"directed", "exploratory"}:
                    raise ValueError
                _text_field(item["title"], "title", 100)
                _text_field(item["goal"], "goal", 500)
                _course_ids(item["selected_course_ids"])
                validate_priority_policy(item["proposed_priority"])
                if item["confirmed_priority"] is not None:
                    validate_priority_policy(item["confirmed_priority"])
                if type(item["actions"]) is not list or len(item["actions"]) > 5:
                    raise ValueError
                for action in item["actions"]:
                    _text_field(action, "action", 300)
                if item["review"] is not None:
                    _text_field(item["review"], "review", 500)
                if type(item["revision"]) is not int or item["revision"] < 1:
                    raise ValueError
                for key in ("created_at", "updated_at"):
                    if not _text(item[key], 40):
                        raise ValueError
                if item["confirmed_at"] is not None and not _text(item["confirmed_at"], 40):
                    raise ValueError
            return tasks
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise ValueError("私有學習任務無法讀取；未覆寫原檔。") from exc

    def _write(self, tasks: builtins.list[dict]) -> None:
        self._safe_path()
        data = json.dumps({"version": 1, "tasks": tasks}, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
        if len(tasks) > MAX_TASKS or len(data) > MAX_BYTES:
            raise ValueError("學習任務儲存空間已滿，請先刪除不再需要的任務。")
        self.storage.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._safe_path()
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="wb", dir=self.storage.parent,
                                             prefix=".study-tasks-", delete=False) as stream:
                temporary = Path(stream.name)
                os.chmod(temporary, 0o600)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.storage)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def list(self) -> builtins.list[dict]:
        with _LOCK:
            return deepcopy(self._read())

    def get(self, task_id: str) -> dict:
        _id(task_id)
        with _LOCK:
            item = next((task for task in self._read() if task["id"] == task_id), None)
            if item is None:
                raise TaskNotFound("找不到學習任務。")
            return deepcopy(item)

    def create(self, payload: object) -> dict:
        if type(payload) is not dict:
            raise ValueError("建立學習任務的欄位無效。")
        payload = cast(dict[str, object], payload)
        if set(payload) != {"kind", "title", "goal", "selected_course_ids", "proposed_priority"}:
            raise ValueError("建立學習任務的欄位無效。")
        if type(payload["kind"]) is not str or payload["kind"] not in {"directed", "exploratory"}:
            raise ValueError("任務類型無效。")
        title = _text_field(payload["title"], "title", 100)
        goal = _text_field(payload["goal"], "goal", 500)
        ids = _course_ids(payload["selected_course_ids"])
        priority = payload["proposed_priority"]
        priority = validate_priority_policy(priority)
        now = datetime.now(timezone.utc).isoformat()
        item = {"id": str(uuid4()), "kind": payload["kind"], "title": title, "goal": goal,
                "selected_course_ids": ids, "proposed_priority": priority,
                "confirmed_priority": None, "confirmed_at": None, "actions": [], "review": None,
                "revision": 1, "created_at": now, "updated_at": now}
        with _LOCK:
            tasks = self._read()
            tasks.append(item)
            self._write(tasks)
        return deepcopy(item)

    def delete(self, task_id: str, expected_revision: object) -> None:
        _id(task_id)
        expected = _revision(expected_revision)
        with _LOCK:
            tasks = self._read()
            for index, item in enumerate(tasks):
                if item["id"] == task_id:
                    if item["revision"] != expected:
                        raise TaskConflict("任務版本已更新，請重新載入後確認。")
                    del tasks[index]
                    self._write(tasks)
                    return
            raise TaskNotFound("找不到學習任務。")

    def transition(self, task_id: str, payload: object) -> dict:
        _id(task_id)
        if type(payload) is not dict:
            raise ValueError("任務更新欄位無效。")
        payload = cast(dict[str, object], payload)
        if "expected_revision" not in payload or "operation" not in payload:
            raise ValueError("任務更新欄位無效。")
        expected = _revision(payload["expected_revision"])
        operation = payload["operation"]
        fields = {"confirm": {"expected_revision", "operation"},
                  "add_action": {"expected_revision", "operation", "text"},
                  "review": {"expected_revision", "operation", "text"}}
        if type(operation) is not str or operation not in fields or set(payload) != fields[operation]:
            raise ValueError("任務更新欄位無效。")
        value = _text_field(payload["text"], operation, 500 if operation == "review" else 300) if operation != "confirm" else None
        with _LOCK:
            tasks = self._read()
            item = next((task for task in tasks if task["id"] == task_id), None)
            if item is None:
                raise TaskNotFound("找不到學習任務。")
            if item["revision"] != expected:
                raise TaskConflict("任務版本已更新，請重新載入後確認。")
            if operation == "confirm":
                if item["confirmed_priority"] is not None:
                    raise TaskConflict("優先順序已確認。")
                item["confirmed_priority"] = item["proposed_priority"]
                item["confirmed_at"] = datetime.now(timezone.utc).isoformat()
            elif operation == "add_action":
                if item["confirmed_priority"] is None or item["review"] is not None:
                    raise TaskConflict("請先確認優先順序；已回顧任務不可再加入行動。")
                if len(item["actions"]) >= 5:
                    raise TaskConflict("每個任務最多保存 5 項行動。")
                item["actions"].append(value)
            else:
                if not item["actions"] or item["review"] is not None:
                    raise TaskConflict("先保存至少一項行動，才能回顧一次。")
                item["review"] = value
            item["revision"] += 1
            item["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._write(tasks)
            return deepcopy(item)
