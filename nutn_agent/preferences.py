"""Explicitly saved local planning preferences."""

from __future__ import annotations

from pathlib import Path

from .record_manager import RecordConflict, _atomic_json, _locked, _safe
from .student_records import TERM, _json_bytes

PRIVATE_FILE = Path(__file__).resolve().parents[1] / ".local" / "private" / "preferences.json"
DEFAULTS = {"entry_year": 112, "interest": "", "max_credits": 18,
            "term_count": 4, "start_term": None}
MAX_BYTES = 4096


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
    _safe(storage)
    if not storage.exists():
        return None
    with storage.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Preferences are too large.")
    parsed = _json_bytes(data)
    if (not isinstance(parsed, dict) or set(parsed) != {"version", "preferences"}
            or type(parsed["version"]) is not int or parsed["version"] < 1):
        raise ValueError("Invalid saved preferences.")
    if parsed["preferences"] is not None:
        _validated(parsed["preferences"])
    return parsed


def get_preferences(*, storage: Path = PRIVATE_FILE) -> dict:
    with _locked(storage):
        saved = _read(storage)
        return {"version": saved["version"] if saved else 0,
                **(saved["preferences"] if saved and saved["preferences"] is not None else DEFAULTS)}


def get_saved_preferences(*, storage: Path = PRIVATE_FILE) -> dict | None:
    with _locked(storage):
        saved = _read(storage)
        return dict(saved["preferences"]) if saved and saved["preferences"] is not None else None


def _version(saved: dict | None, expected_version: int) -> int:
    if type(expected_version) is not int or expected_version < 0:
        raise ValueError("Invalid expected version.")
    current = saved["version"] if saved else 0
    if expected_version != current:
        raise RecordConflict("Preference version changed.")
    return current


def save_preferences(payload: dict, *, expected_version: int,
                     storage: Path = PRIVATE_FILE) -> dict:
    values = _validated(payload)
    with _locked(storage):
        version = _version(_read(storage), expected_version) + 1
        _atomic_json(storage, {"version": version, "preferences": values}, limit=MAX_BYTES)
        return {"version": version, **values}


def clear_preferences(*, expected_version: int, storage: Path = PRIVATE_FILE) -> dict:
    with _locked(storage):
        version = _version(_read(storage), expected_version) + 1
        _atomic_json(storage, {"version": version, "preferences": None}, limit=MAX_BYTES)
        return {"version": version, **DEFAULTS}
