"""Explicitly saved local planning preferences."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from .private_storage import atomic_json, json_bytes, locked, private_path, refuse_symlinks
from .record_manager import RecordConflict
from .record_snapshots import TERM

DEFAULTS = {"entry_year": 112, "interest": "", "max_credits": 18,
            "term_count": 4, "start_term": None}
PLANNING_DEFAULTS = {key: value for key, value in DEFAULTS.items() if key != "interest"}
MAX_BYTES = 16384
MAX_INTERESTS = 8
ITEM_FIELDS = {"id", "value", "type", "source", "owner", "version", "expires_at"}


def _aggregate(items: list[dict]) -> str:
    result = "、".join(item["value"] for item in items)
    if len(result) > 500:
        raise ValueError("Interests are too long.")
    return result


def _legacy_items(saved: dict | None) -> list[dict]:
    if not saved:
        return []
    if "interest_items" in saved:
        return [dict(item) for item in saved["interest_items"]]
    value = saved["preferences"]["interest"] if saved["preferences"] else ""
    if not value:
        return []
    return [{"id": "legacy", "value": value, "type": "interest",
             "source": "agent_confirmed" if "interest_memory" in saved else "preferences",
             "owner": "local_user",
             "version": saved["version"], "expires_at": None}]


def _validated_items(items: object, version: int) -> list[dict]:
    if not isinstance(items, list) or len(items) > MAX_INTERESTS:
        raise ValueError("Invalid saved interests.")
    ids = set()
    for item in items:
        if (not isinstance(item, dict) or set(item) != ITEM_FIELDS
                or type(item["id"]) is not str
                or not (item["id"] == "legacy" or len(item["id"]) == 32 and
                        all(char in "0123456789abcdef" for char in item["id"]))
                or item["id"] in ids or type(item["value"]) is not str
                or not item["value"].strip() or item["value"] != item["value"].strip()
                or any(ord(char) < 32 or ord(char) == 127 for char in item["value"])
                or item["type"] != "interest"
                or item["source"] not in ("preferences", "agent_confirmed")
                or item["owner"] != "local_user"
                or type(item["version"]) is not int or not 1 <= item["version"] <= version
                or item["expires_at"] is not None):
            raise ValueError("Invalid saved interests.")
        ids.add(item["id"])
    _aggregate(items)
    return [dict(item) for item in items]


def _validated(value: object) -> dict:
    if not isinstance(value, dict) or set(value) != set(DEFAULTS):
        raise ValueError("Invalid preference fields.")
    if type(value["entry_year"]) is not int or not 100 <= value["entry_year"] <= 199:
        raise ValueError("Invalid entry year.")
    interest = value["interest"]
    if (type(interest) is not str or len(interest) > 500
            or any(ord(char) < 32 or ord(char) == 127 for char in interest)):
        raise ValueError("Invalid interest.")
    if type(value["max_credits"]) is not int or not 3 <= value["max_credits"] <= 24:
        raise ValueError("Invalid max credits.")
    if type(value["term_count"]) is not int or not 1 <= value["term_count"] <= 8:
        raise ValueError("Invalid term count.")
    start = value["start_term"]
    if start is not None and (type(start) is not str or TERM.fullmatch(start) is None):
        raise ValueError("Invalid start term.")
    return dict(value)


def _read(storage: Path) -> dict | None:
    refuse_symlinks(storage)
    if not storage.exists():
        return None
    with storage.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Preferences are too large.")
    parsed = json_bytes(data)
    if (not isinstance(parsed, dict) or not {"version", "preferences"} <= set(parsed)
            or not set(parsed) <= {"version", "preferences", "interest_memory", "interest_items"}
            or type(parsed["version"]) is not int or parsed["version"] < 1):
        raise ValueError("Invalid saved preferences.")
    if parsed["preferences"] is not None:
        _validated(parsed["preferences"])
    if "interest_items" in parsed:
        items = _validated_items(parsed["interest_items"], parsed["version"])
        if parsed["preferences"] is None or parsed["preferences"]["interest"] != _aggregate(items):
            raise ValueError("Saved interest aggregate does not match items.")
    if "interest_memory" in parsed:
        metadata = parsed["interest_memory"]
        if (not isinstance(metadata, dict) or set(metadata) !=
                {"type", "source", "owner", "version", "expires_at"}
                or metadata["type"] != "interest"
                or metadata["source"] != "agent_confirmed"
                or metadata["owner"] != "local_user"
                or type(metadata["version"]) is not int
                or metadata["version"] != parsed["version"]
                or metadata["expires_at"] is not None):
            raise ValueError("Invalid saved interest metadata.")
    return parsed


def get_preferences(*, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    with locked(storage):
        saved = _read(storage)
        return {"version": saved["version"] if saved else 0,
                **(saved["preferences"] if saved and saved["preferences"] is not None else DEFAULTS)}


def get_saved_preferences(*, storage: Path | None = None) -> dict | None:
    if storage is None:
        storage = private_path("preferences.json")
    with locked(storage):
        saved = _read(storage)
        return dict(saved["preferences"]) if saved and saved["preferences"] is not None else None


def read_interest(*, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    with locked(storage):
        saved = _read(storage)
        value = saved["preferences"]["interest"] if saved and saved["preferences"] is not None else ""
        version = saved["version"] if saved else 0
        metadata = (saved.get("interest_memory") if saved else None) or {
            "type": "interest", "source": "preferences", "owner": "local_user",
            "version": version, "expires_at": None,
        }
        return {"version": version, "interest": value or None, "memory": metadata,
                "interests": _legacy_items(saved)}


def _version(saved: dict | None, expected_version: int) -> int:
    if type(expected_version) is not int or expected_version < 0:
        raise ValueError("Invalid expected version.")
    current = saved["version"] if saved else 0
    if expected_version != current:
        raise RecordConflict("Preference version changed.")
    return current


def save_preferences(payload: dict, *, expected_version: int,
                     storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    values = _validated(payload)
    with locked(storage):
        saved = _read(storage)
        version = _version(saved, expected_version) + 1
        updated = {"version": version, "preferences": values}
        if saved and "interest_items" in saved:
            if values["interest"] != saved["preferences"]["interest"]:
                raise ValueError("Interest entries require an approved mutation.")
            updated["interest_items"] = saved["interest_items"]
            if "interest_memory" in saved:
                updated["interest_memory"] = {**saved["interest_memory"], "version": version}
        atomic_json(storage, updated, limit=MAX_BYTES)
        return {"version": version, **values}


def _change_planning_preferences(changes: dict, *, expected_version: int,
                                 storage: Path) -> dict:
    if not isinstance(changes, dict) or set(changes) != set(PLANNING_DEFAULTS):
        raise ValueError("Invalid planning preference fields.")
    with locked(storage):
        saved = _read(storage)
        version = _version(saved, expected_version)
        values = dict(saved["preferences"] if saved and saved["preferences"] is not None else DEFAULTS)
        values.update(changes)
        values = _validated(values)
        updated_version = version + 1
        updated = {"version": updated_version, "preferences": values}
        if saved and "interest_memory" in saved:
            updated["interest_memory"] = {**saved["interest_memory"], "version": updated_version}
        if saved and "interest_items" in saved:
            updated["interest_items"] = saved["interest_items"]
        atomic_json(storage, updated, limit=MAX_BYTES)
        return {"version": updated_version, **values}


def save_planning_preferences(payload: dict, *, expected_version: int,
                              storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    return _change_planning_preferences(payload, expected_version=expected_version, storage=storage)


def reset_planning_preferences(*, expected_version: int,
                               storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    return _change_planning_preferences(PLANNING_DEFAULTS, expected_version=expected_version,
                                        storage=storage)


def update_interest(interest: str | None, *, expected_version: int,
                    storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    if interest is not None and (type(interest) is not str or not interest.strip()):
        raise ValueError("Interest must be nonempty text or null for revocation.")
    interest = interest.strip() if interest is not None else None
    with locked(storage):
        saved = _read(storage)
        version = _version(saved, expected_version)
        items = _legacy_items(saved)
        if len(items) > 1:
            raise ValueError("Use a specific interest ID for this change.")
        if not items and interest is None:
            return {"version": version, "interest": None, "changed": False}
        operation = "update" if items else "add"
        return _change_interest_locked(saved, version, operation if interest else "remove",
                                       items[0]["id"] if items else None, interest, storage)


def change_interest(operation: str, *, target_id: str | None, value: str | None,
                    expected_version: int, storage: Path | None = None,
                    new_id: str | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    if operation not in ("add", "update", "remove"):
        raise ValueError("Invalid interest operation.")
    if operation == "add" and target_id is not None or operation != "add" and type(target_id) is not str:
        raise ValueError("Invalid interest target.")
    if operation == "remove" and value is not None or operation != "remove" and (
            type(value) is not str or not value.strip() or value != value.strip()):
        raise ValueError("Invalid interest value.")
    if ((operation != "add" and new_id is not None) or
            (new_id is not None and (type(new_id) is not str or len(new_id) != 32 or
             any(char not in "0123456789abcdef" for char in new_id)))):
        raise ValueError("Invalid new interest ID.")
    with locked(storage):
        saved = _read(storage)
        version = _version(saved, expected_version)
        return _change_interest_locked(saved, version, operation, target_id, value, storage,
                                       new_id=new_id)


def _change_interest_locked(saved: dict | None, version: int, operation: str,
                            target_id: str | None, value: str | None, storage: Path,
                            new_id: str | None = None) -> dict:
    items = _legacy_items(saved)
    positions = [index for index, item in enumerate(items) if item["id"] == target_id]
    if operation != "add" and len(positions) != 1:
        raise RecordConflict("Interest target changed.")
    if operation == "add":
        if len(items) >= MAX_INTERESTS:
            raise ValueError("Too many saved interests.")
        if new_id is not None and any(item["id"] == new_id for item in items):
            raise RecordConflict("Interest ID changed.")
        if any(item["value"] == value for item in items):
            return {"version": version, "interest": _aggregate(items) or None,
                    "interests": items, "changed": False}
        items.append({"id": new_id or uuid4().hex, "value": value, "type": "interest",
                      "source": "agent_confirmed", "owner": "local_user",
                      "version": version + 1, "expires_at": None})
    elif operation == "update":
        if items[positions[0]]["value"] == value:
            return {"version": version, "interest": _aggregate(items) or None,
                    "interests": items, "changed": False}
        items[positions[0]] = {**items[positions[0]], "value": value,
                               "source": "agent_confirmed", "version": version + 1}
    else:
        items.pop(positions[0])
    aggregate = _aggregate(items)
    values = dict(saved["preferences"] if saved and saved["preferences"] is not None else DEFAULTS)
    values["interest"] = aggregate
    _validated(values)
    updated = {"version": version + 1, "preferences": values, "interest_items": items,
               "interest_memory": {"type": "interest", "source": "agent_confirmed",
                                   "owner": "local_user", "version": version + 1,
                                   "expires_at": None}}
    atomic_json(storage, updated, limit=MAX_BYTES)
    return {"version": version + 1, "interest": aggregate or None,
            "interests": items, "changed": True}


def clear_preferences(*, expected_version: int, storage: Path | None = None) -> dict:
    if storage is None:
        storage = private_path("preferences.json")
    with locked(storage):
        version = _version(_read(storage), expected_version) + 1
        atomic_json(storage, {"version": version, "preferences": None}, limit=MAX_BYTES)
        return {"version": version, **DEFAULTS}
