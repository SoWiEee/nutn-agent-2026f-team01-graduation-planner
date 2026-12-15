"""Append-only, fail-soft record of safety decisions; stores hashes, never raw text."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from .privacy import redact

AUDIT_PATH = Path(__file__).resolve().parents[1] / ".local" / "private" / "safety-audit.jsonl"
_lock = Lock()


def record(surface: str, decision: str, reason_code: str, value: object = "", *,
           count: int | None = None) -> None:
    """decision is allowed, blocked or clarify; the input is redacted before hashing."""
    try:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False,
                                                               sort_keys=True, default=str)
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "surface": surface,
                 "decision": decision, "reason_code": reason_code,
                 "input_sha256": hashlib.sha256(redact(text)[0].encode("utf-8")).hexdigest()}
        if count is not None:
            entry["count"] = count
        path = Path(os.environ.get("NUTN_SAFETY_AUDIT_PATH") or AUDIT_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _lock, path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass  # Logging must never break a request.


def redacted(surface: str, text: str) -> str:
    """Redact Gemini-bound user text and log only how many identifiers were replaced."""
    clean, findings = redact(text)
    if findings:
        record(surface, "allowed", "pii_redacted", clean, count=len(findings))
    return clean
