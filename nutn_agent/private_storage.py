"""The one place that decides where private student data lives (override: NUTN_PRIVATE_DIR)."""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def private_root() -> Path:
    """Read at call time so tests and scripts can redirect storage after import."""
    value = os.environ.get("NUTN_PRIVATE_DIR")
    if not value:
        return REPO / ".local" / "private"
    root = Path(value)
    if not root.is_absolute():
        raise ValueError("NUTN_PRIVATE_DIR must be an absolute path.")
    resolved = root.resolve()
    if resolved.is_relative_to(REPO) and not resolved.is_relative_to(REPO / ".local"):
        raise ValueError("NUTN_PRIVATE_DIR must be outside the repository or under its .local directory.")
    # Unresolved on purpose: callers' symlink checks must see the configured path.
    return root


def private_path(name: str) -> Path:
    if type(name) is not str or name in ("", ".", "..") or Path(name).name != name:
        raise ValueError("Invalid private file name.")
    return private_root() / name
