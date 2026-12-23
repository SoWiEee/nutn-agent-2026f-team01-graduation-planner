"""Where private student data lives (override: NUTN_PRIVATE_DIR) and how its files are locked, read and written."""

from __future__ import annotations

import json
import os
import tempfile
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

REPO = Path(__file__).resolve().parents[1]
MAX_BYTES = 262_144
MAX_STORED_BYTES = 524_288
LOCAL_LOCK = RLock()


class PrivatePathError(ValueError):
    """The file, or a folder above it, is a symlink."""


class PrivateSizeError(ValueError):
    """The content is larger than its file may be."""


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


def refuse_symlinks(path: Path) -> None:
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise PrivatePathError("Private storage cannot be a symlink.")


@contextmanager
def locked(storage: Path):
    """Serialize threads before acquiring the shared cross-process file lock."""
    with LOCAL_LOCK:
        with _file_locked(storage):
            yield


@contextmanager
def _file_locked(storage: Path):
    """Coordinate managed writes and legacy CLI imports across processes."""
    refuse_symlinks(storage)
    storage.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        os.chmod(storage.parent, 0o700)
    lock_path = storage.parent / ".planner.lock"
    refuse_symlinks(lock_path)
    with lock_path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            if os.fstat(stream.fileno()).st_size == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def read_json(path: Path, *, limit: int = MAX_BYTES) -> object:
    """The stored JSON, or None when there is no file; call it inside locked() to change what it returns."""
    refuse_symlinks(path)
    if not path.exists():
        return None
    data = json_bytes(read_limited(path, limit))
    if data is None:
        raise ValueError("JSON file holds no data.")  # None means "no file": callers would write over this one
    return data


def atomic_json(path: Path, data: dict, *, limit: int = MAX_STORED_BYTES, replace: bool = True) -> None:
    """Write the whole file or leave the old one; replace=False refuses to overwrite."""
    refuse_symlinks(path)
    serialized = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(serialized) > limit:
        raise PrivateSizeError("Private data is too large.")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, prefix=".planner-", delete=False) as stream:
            temporary = Path(stream.name)
            os.chmod(temporary, 0o600)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        refuse_symlinks(path)
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _pairs(items: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("JSON contains duplicate fields.")
        result[key] = value
    return result


def json_bytes(data: bytes) -> object:
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Invalid number.")))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Invalid UTF-8 JSON.") from None


def clean_text(value: object, limit: int) -> bool:
    return isinstance(value, str) and 0 < len(value) <= limit and value == value.strip() and all(
        unicodedata.category(char)[0] != "C" for char in value
    )


def read_limited(path: Path, limit: int = MAX_BYTES) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise PrivateSizeError("JSON file is too large.")
    return data
